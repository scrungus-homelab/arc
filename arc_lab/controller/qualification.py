"""Explicit, grade-only comparison of a paused campaign's accepted tree with main."""

import os
import subprocess
import uuid

from psycopg.types.json import Jsonb

from . import dispatch, enrollment, graph, live, resources
from .live_jobs import template
from .storage import audit, encode, store


def eligible(owner, spec):
    return (
        owner["desired"] == "paused"
        and not owner["blockers"]
        and owner["unknowns"] == owner["waived_unknowns"]
        and owner["revision"] == spec["promotion"]["revision"]
    )


def previous(db, name, comparison, revision):
    return db.execute(
        """SELECT operation::text,state,evidence FROM arc_work
           WHERE campaign=%s AND spec->'promotion'->>'comparison'=%s
           AND spec->'promotion'->>'revision'=%s ORDER BY created DESC LIMIT 1""",
        (name, comparison, str(revision)),
    ).fetchone()


def request(db, args):
    """Serialize requests with control changes. No provider turn or Git write."""
    name = args.name
    if not 1 <= len(args.reason.strip()) <= 500:
        raise ValueError("review reason required")
    with db.transaction():
        owner = db.execute(
            "SELECT * FROM arc_campaign WHERE name=%s FOR UPDATE", (name,)
        ).fetchone()
        if not owner or owner["revision"] != args.revision:
            raise ValueError("stale campaign revision")
        prior = previous(db, name, args.comparison, args.revision)
        if prior:
            return prior
        inputs = {}
        check = enrollment.promotion_check(db, name, inputs=inputs)
        if (
            check["stage"] != "benchmark_required"
            or check["comparison"] != args.comparison
        ):
            raise ValueError("comparison unavailable or stale")
        p = inputs["policy"]
        criteria = p.get("promotion_criteria")
        if (
            p.get("transport") != "mounted-v1"
            or not isinstance(criteria, dict)
            or not criteria
            or "seed_batches" in p
        ):
            raise ValueError("review a mounted promotion benchmark first")
        if "resources" in p:
            resources.check_quota(p["resources"])
        parent = db.execute(
            """SELECT s.attempt FROM arc_work w JOIN arc_workspace s
               ON s.operation=coalesce((w.spec->>'nomination')::uuid,w.operation)
               WHERE w.operation=%s AND s.role='worker' AND s.result IS NOT NULL""",
            (inputs["accepted"],),
        ).fetchone()
        if not parent:
            raise ValueError("mounted acceptance required")
        op = str(uuid.uuid4())
        binding = dict(check, parent=str(parent["attempt"]))
        spec = dict(
            director_version=3,
            live=p,
            promotion=binding,
            framework=os.environ["ARC_RELEASE"],
            snapshot=dict(main=check["main"], base=check["main"]),
        )
        req = dict(
            operation=op,
            role="grade",
            package=p["package"],
            base=check["main"],
            paths=p["paths"],
            files=inputs["files"],
            changes=inputs["changes"],
            criteria=criteria,
            promotion=dict(comparison=args.comparison, research=check["research"]),
        )
        db.execute(
            """INSERT INTO arc_work(operation,campaign,generation,spec,state)
               SELECT %s,%s,generation,%s,'dispatching' FROM arc_version""",
            (op, name, Jsonb(spec)),
        )
        work = dict(operation=op, campaign=name, spec=spec)
        workspace = dispatch.reserve(db, work, req, p["evaluator"])
        body = template(p["evaluator"], req, workspace)
        db.execute(
            "INSERT INTO arc_review(operation,request) VALUES (%s,%s)",
            (op, Jsonb(body)),
        )
        audit(db, op, name, "promotion-benchmark", "cli", args.reason, binding)
        return previous(db, name, args.comparison, args.revision)


def advance(leader, op, runtime):
    db = leader.db
    w = db.execute(
        """SELECT w.*,r.request FROM arc_work w JOIN arc_review r USING(operation)
           WHERE w.operation=%s AND state IN ('dispatching','submitted')""",
        (op,),
    ).fetchone()
    if not w:
        return
    spec = w["spec"]
    p, binding = spec["live"], spec["promotion"]
    gpu = p.get("resources", {}).get("gpu_count") == 1
    try:
        req, recovered = dispatch.restore(db, op, "grade", w["request"], w["job_uid"])
        if (
            gpu
            and recovered[0]["state"] == "allocated"
            and db.execute(
                """SELECT FROM arc_work w JOIN arc_review USING(operation)
               WHERE w.operation<>%s AND w.spec->'live'->'resources'->>'gpu_count'='1'
               AND w.state IN ('dispatching','submitted','unknown')
               AND (NOT (w.spec ? 'promotion') OR (w.created,w.operation)<(%s,%s))""",
                (op, w["created"], op),
            ).fetchone()
        ):
            return
        if recovered[0]["state"] in ("allocated", "preparing", "sealed"):
            owner = db.execute(
                "SELECT * FROM arc_campaign WHERE name=%s", (w["campaign"],)
            ).fetchone()
            if not eligible(owner, spec) or live.policy(owner) != p:
                raise ValueError("policy changed")
        outcome = dispatch.poll(
            leader,
            runtime.gpu if gpu else runtime.evaluator,
            req,
            w["request"],
            p.get("resources"),
            recovered=recovered,
        )
        if not outcome:
            return
        state, uid, result = outcome
        with db.transaction():
            leader.fence()
            if state == "unknown":
                return live.block(db, w, "unresolved benchmark", True)
            db.execute("UPDATE arc_review SET job_uid=%s WHERE operation=%s", (uid, op))
            if state == "submitted":
                db.execute(
                    "UPDATE arc_work SET state='submitted',job_uid=%s WHERE operation=%s",
                    (uid, op),
                )
                return
            verdict = result["verdict"]
            evidence = result["evidence"]
            if (
                verdict not in ("passed", "failed", "measured")
                or not isinstance(evidence, dict)
                or not evidence
            ):
                raise ValueError("invalid benchmark evidence")
            current = db.execute(
                "SELECT * FROM arc_campaign WHERE name=%s FOR UPDATE", (w["campaign"],)
            ).fetchone()
            with runtime.repository(w["campaign"], binding["repository"]) as repo:
                refs = repo.heads()
            fresh = (
                eligible(current, spec)
                and live.policy(current) == p
                and refs.get("refs/heads/main") == binding["main"]
                and refs.get("refs/heads/arc/research") == binding["research"]
            )
            qualified = bool(
                fresh
                and verdict == "passed"
                and evidence.get("comparison") == binding["comparison"]
                and evidence.get("checks_passed") is True
                and all(
                    isinstance(evidence.get(k), dict) and evidence[k]
                    for k in ("baseline", "candidate")
                )
            )
            report = dict(
                result,
                head=binding["research"],
                main=binding["main"],
                comparison=binding["comparison"],
                job_uid=uid,
                qualified=qualified,
            )
            key = store(db, encode(report))
            graph.node(
                db,
                w["campaign"],
                "evaluation",
                "Promotion benchmark",
                "Ready for review" if qualified else "Not qualified for promotion",
                author="evaluator",
                operation=op,
                evidence=key,
                status=verdict if qualified else "unqualified",
                metadata=dict(
                    base=binding["main"],
                    head=binding["research"],
                    evaluator=p["evaluator"],
                    package=p["package"],
                    qualified=qualified,
                ),
            )
            db.execute(
                "UPDATE arc_review SET result=%s WHERE operation=%s",
                (Jsonb(report), op),
            )
            db.execute(
                """UPDATE arc_work SET state='finished',job_uid=%s,evidence=%s,updated=now()
                   WHERE operation=%s""",
                (uid, key, op),
            )
    except (ValueError, TypeError, KeyError, subprocess.SubprocessError):
        with db.transaction():
            leader.fence()
            live.block(db, w, "benchmark verification failed", True)
