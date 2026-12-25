"""Read-only Git verification and revision-bound operator review."""

import json
import os
import re
import uuid

from psycopg.types.json import Jsonb

from . import graph, live, mounted, resources, session, workspace
from .repository import BRANCH, open_repository
from .storage import audit, digest, encode


def verify(name):
    repo = json.loads(os.environ["ARC_REPOSITORIES"])[name]
    if not live.registration(name, repo):
        raise ValueError("missing repository connection")
    with open_repository(name, repo) as git:
        heads = git.heads()
    if BRANCH not in heads or "refs/heads/main" not in heads:
        raise ValueError("verify main and arc/research before enrollment")
    return dict(repository=repo, main=heads["refs/heads/main"], research=heads[BRANCH])


def review(db, args):
    """Resolve one historical finding with evidence. Never alter usage, budget or approval."""
    refs = verify(args.name)
    if not re.fullmatch("[0-9a-f]{64}", args.evidence) or not args.reason.strip():
        raise ValueError("provide evidence SHA-256 and review reason")
    with db.transaction():
        c = db.execute(
            "SELECT * FROM arc_campaign WHERE name=%s FOR UPDATE", (args.name,)
        ).fetchone()
        if (
            not c
            or c["mode"] != "subscription"
            or c["desired"] != "paused"
            or c["revision"] != args.revision
            or refs["repository"] != c["repository"]
            or c["source_digest"] != args.source
            or args.finding not in c["blockers"]
            or args.finding not in c["report"]["blockers"]
            or db.execute(
                "SELECT 1 FROM arc_work WHERE campaign=%s", (args.name,)
            ).fetchone()
        ):
            raise ValueError(
                "expected paused, unused import with matching finding and revision"
            )
        blockers = c["blockers"].copy()
        blockers.remove(args.finding)
        db.execute(
            """UPDATE arc_campaign SET blockers=%s,approved=NULL,approval_binding=NULL,
                      revision=revision+1,updated=now() WHERE name=%s""",
            (Jsonb(blockers), args.name),
        )
        audit(
            db,
            str(uuid.uuid4()),
            args.name,
            "import-review",
            "operator",
            args.reason,
            dict(
                refs=refs,
                finding=args.finding,
                source=args.source,
                evidence=args.evidence,
                revision=args.revision,
            ),
        )
        return dict(name=args.name, remaining=blockers, revision=args.revision + 1)


def preflight(db, name):
    refs = verify(name)
    c = db.execute("SELECT * FROM arc_campaign WHERE name=%s", (name,)).fetchone()
    if not c:
        return dict(refs, registered=False)
    result = dict(
        refs,
        registered=True,
        desired=c["desired"],
        revision=c["revision"],
        package=c["package"],
        unknowns=c["unknowns"],
        waived_unknowns=c["waived_unknowns"],
        remaining=live.remaining(c),
        blockers=c["blockers"],
        source=c["source_digest"],
        eligible=False,
    )
    if c["repository"] != refs["repository"]:
        raise ValueError("repository binding mismatch")
    if live.ready(c):
        policy = live.policy(c)
        if "resources" in policy:
            result.update(
                effective=policy["resources"],
                quota=resources.check_quota(policy["resources"]),
            )
        previous = db.execute(
            "SELECT * FROM arc_upstream WHERE campaign=%s", (name,)
        ).fetchone()
        accepted = db.execute(
            """SELECT body FROM arc_node WHERE campaign=%s AND kind='acceptance'
            AND author='controller' ORDER BY id DESC LIMIT 1""",
            (name,),
        ).fetchone()
        expected = accepted["body"] if accepted else policy["base"]
        if refs["research"] != expected:
            raise ValueError("unexpected research tip")
        with open_repository(name, c["repository"]) as git:
            snap = git.snapshot(expected, policy["paths"], previous)
        if snap["main"] != refs["main"]:
            raise ValueError("main moved during preflight")
        request = live.packet(
            dict(
                live=policy,
                operation=str(uuid.uuid4()),
                snapshot=snap,
                context=graph.context(db, name),
            ),
            "mastermind",
        )
        for path in snap["files"]:
            session.workspace_path(path)
        raw = encode(request)
        if policy.get("transport") == "mounted-v1":
            files = mounted.pack(request, {})
            limit = policy.get("workspace_bytes", mounted.MAX_INPUT)
            total = sum(map(len, files.values()))
            fits = (
                total <= limit
                and len(raw) <= session.MAX_REQUEST
                and all(workspace.path_allowed(k, "mastermind") for k in files)
            )
            result.update(workspace_bytes=total, workspace_limit=limit)
        else:
            try:
                session.request_bytes(raw)
                fits = True
            except ValueError:
                fits = False
        result.update(
            policy=digest(encode(policy)),
            source_bytes=len(encode(snap)),
            request_bytes=len(raw),
            transport=policy.get("transport", "inline"),
            eligible=c["desired"] == "paused" and fits,
        )
    return result


def bind_package(db, args):
    """Explicitly activate a reviewed GitOps package on a paused import."""
    refs = verify(args.name)
    configured = json.loads(os.environ["ARC_CAMPAIGNS"])[args.name]
    if (
        not args.reason.strip()
        or not re.fullmatch("[0-9a-f]{64}", args.evidence)
        or not re.fullmatch(live.PIN, args.package)
        or configured["package"] != args.package
        or configured["repository"] != refs["repository"]
        or configured["base"] != refs["research"]
        or not re.fullmatch(live.IMAGE.format("evaluator"), configured["evaluator"])
    ):
        raise ValueError(
            "reviewed policy, evaluator, research ref and evidence required"
        )
    with open_repository(args.name, refs["repository"]) as repo:
        repo.git("fetch", "--depth=1", "--no-tags", repo.remote, args.package)
        manifest = json.loads(repo.git("show", args.package + ":.arc/project.json"))
        if (
            manifest.get("api") != 1
            or manifest.get("name") != args.name
            or not manifest.get("evaluator")
        ):
            raise ValueError("wrong project manifest")
    with db.transaction():
        c = db.execute(
            "SELECT * FROM arc_campaign WHERE name=%s FOR UPDATE", (args.name,)
        ).fetchone()
        if (
            not c
            or c["mode"] != "subscription"
            or c["desired"] != "paused"
            or c["revision"] != args.revision
            or c["repository"] != refs["repository"]
            or db.execute(
                "SELECT 1 FROM arc_work WHERE campaign=%s AND state NOT IN ('failed','finished')",
                (args.name,),
            ).fetchone()
        ):
            raise ValueError("pause, drain and verify the campaign revision")
        db.execute(
            """UPDATE arc_campaign SET package=%s,approved=NULL,approval_binding=NULL,
                   revision=revision+1,updated=now() WHERE name=%s""",
            (args.package, args.name),
        )
        audit(
            db,
            str(uuid.uuid4()),
            args.name,
            "bind-package",
            "operator",
            args.reason,
            dict(
                before=c["package"],
                after=args.package,
                evaluator=configured["evaluator"],
                refs=refs,
                evidence=args.evidence,
                revision=args.revision,
            ),
        )
        return dict(name=args.name, package=args.package, revision=args.revision + 1)


def promotion_check(db, name, *, inputs=None):
    """Read-only review of the full delta. This never grants publication authority."""
    from .. import promotion
    from .repository import validate_changes

    refs = verify(name)
    c = db.execute("SELECT * FROM arc_campaign WHERE name=%s", (name,)).fetchone()
    if not c or c["repository"] != refs["repository"] or c["mode"] != "subscription":
        raise ValueError("repository binding mismatch")
    result = dict(refs, revision=c["revision"], package=c["package"], publishable=False)
    if (
        c["desired"] != "paused"
        or c["blockers"]
        or c["unknowns"] != c["waived_unknowns"]
    ):
        return dict(result, stage="blocked", reason="pause and reconcile campaign")
    if db.execute(
        """SELECT FROM arc_work WHERE campaign=%s
            AND state NOT IN ('failed','finished')""",
        (name,),
    ).fetchone():
        return dict(result, stage="blocked", reason="drain unresolved work")
    policy = live.policy(c)
    main, tip = refs["main"], refs["research"]
    accepted = db.execute(
        """SELECT n.body,w.spec,w.evidence,w.operation FROM arc_node n
        JOIN arc_work w ON n.operation=w.operation AND n.campaign=w.campaign
        WHERE n.campaign=%s AND n.kind='acceptance' AND n.author='controller'
          AND w.state='finished' ORDER BY n.id DESC LIMIT 1""",
        (name,),
    ).fetchone()
    if not accepted or accepted["body"] != tip or not accepted["evidence"]:
        return dict(
            result, stage="blocked", reason="no verified acceptance at research tip"
        )
    if any(
        accepted["spec"]["live"].get(k) != policy.get(k)
        for k in ("package", "evaluator", "paths", "criteria")
    ):
        return dict(result, stage="blocked", reason="review changed evaluator policy")
    with open_repository(name, refs["repository"]) as git:
        snap = git.snapshot(tip, policy["paths"])
        if snap["main"] != main or snap["pending"] or tip == main:
            return dict(
                result,
                stage="blocked",
                reason="integrate current main before comparison",
            )
        before = git._files(main, policy["paths"])
        after = snap["files"]
        changes = {
            path: after.get(path)
            for path in before.keys() | after.keys()
            if before.get(path) != after.get(path)
        }
        raw = git.git("diff", "--no-renames", "--name-only", "-z", main, tip, "--")
        paths = {p.decode() for p in raw.split(b"\0") if p}
        if (
            not changes
            or paths != set(changes)
            or validate_changes(before, changes, policy["paths"]) != after
        ):
            raise ValueError("proposal includes unreviewed changes")
        snapshot = promotion.inspect(git.git, git.remote, main, tip)
    if inputs is not None:
        inputs.update(
            policy=policy,
            files=before,
            changes=changes,
            accepted=str(accepted["operation"]),
        )
    summary = dict(
        result,
        stage="benchmark_required",
        files=len(changes),
        snapshot_exists=snapshot,
        accepted_receipt=accepted["evidence"],
        comparison=digest(
            encode(
                dict(main=main, tip=tip, policy=policy, files=before, changes=changes)
            )
        ),
    )

    row = db.execute(
        """SELECT w.evidence,a.data FROM arc_work w JOIN arc_artifact a ON a.digest=w.evidence
           WHERE w.campaign=%s AND w.spec->'promotion'->>'comparison'=%s
           AND w.spec->'promotion'->>'revision'=%s AND w.state='finished'
           ORDER BY w.created DESC LIMIT 1""",
        (name, summary["comparison"], str(c["revision"])),
    ).fetchone()
    if row:
        raw = bytes(row["data"])
        if digest(raw) != row["evidence"]:
            raise ValueError("benchmark receipt corrupted")
        report = json.loads(raw)
        summary.update(
            stage="review_required" if report["qualified"] is True else "not_qualified",
            benchmark_receipt=row["evidence"],
        )
    return summary


def allowance(db, args):
    """Apply one owner decision to a documented waiver in a frozen import."""
    if (
        not re.fullmatch("[0-9a-f]{64}", args.evidence)
        or not 1 <= len(args.reason.strip()) <= 500
    ):
        raise ValueError("provide review evidence and a reason")
    refs = verify(args.name)
    with db.transaction():
        c = db.execute(
            "SELECT * FROM arc_campaign WHERE name=%s FOR UPDATE", (args.name,)
        ).fetchone()
        if (
            not c
            or c["mode"] != "subscription"
            or c["desired"] != "paused"
            or c["revision"] != args.revision
            or c["repository"] != refs["repository"]
            or c["approved"] is not None
            or c["source_digest"] != args.source
            or digest(encode(c["report"])) != args.source
            or c["unknowns"] != 1
            or c["waived_unknowns"] != 0
            or c["report"]["unknowns"] != 1
            or c["spent"] != args.spent
            or c["report"]["spent"] != args.spent
            or c["ceiling"] is None
            or c["ceiling"] != c["report"]["ceiling"]
            or not max(c["spent"], c["ceiling"])
            < args.ceiling
            <= min(c["budget"], c["report"]["budget"])
            or db.execute(
                "SELECT 1 FROM arc_work WHERE campaign=%s", (args.name,)
            ).fetchone()
        ):
            raise ValueError(
                "expected an unchanged paused import and a bounded new allowance"
            )
        usage = db.execute(
            """SELECT coalesce(sum(tokens),0) AS spent,
               array_agg(operation) FILTER(WHERE tokens IS NULL) AS missing
               FROM arc_usage WHERE campaign=%s""",
            (args.name,),
        ).fetchone()
        waivers = db.execute(
            """SELECT path,record FROM arc_history WHERE campaign=%s AND relation='receipt_waivers'
               AND record->>'operation'=%s AND record->>'campaign'=%s""",
            (args.name, args.operation, c["original_id"]),
        ).fetchall()
        if (
            usage["missing"] != [args.operation]
            or usage["spent"] != args.spent
            or len(waivers) != 1
            or waivers[0]["record"].get("measured_ceiling") != c["ceiling"]
        ):
            raise ValueError("missing matching historical waiver")
        # Recheck the original archived SQLite row, independently of the JSON index.
        from . import handoff, legacy

        with legacy.open_snapshot(
            handoff.read(db, c["report"]["files"][waivers[0]["path"]])
        ) as snapshot:
            rows = snapshot.execute(
                "SELECT * FROM receipt_waivers WHERE operation=? AND campaign=?",
                (args.operation, c["original_id"]),
            ).fetchall()
            if len(rows) != 1 or dict(rows[0]) != waivers[0]["record"]:
                raise ValueError("waiver archive mismatch")
        db.execute(
            """UPDATE arc_campaign SET ceiling=%s,waived_unknowns=1,
               approval_binding=NULL,revision=revision+1,updated=now() WHERE name=%s""",
            (args.ceiling, args.name),
        )
        after = dict(ceiling=args.ceiling, waived_unknowns=1)
        audit(
            db,
            str(uuid.uuid4()),
            args.name,
            "review-allowance",
            "operator",
            args.reason,
            dict(
                before=dict(ceiling=c["ceiling"], waived_unknowns=0),
                after=after,
                evidence=args.evidence,
                operation=args.operation,
                source=args.source,
                refs=refs,
                revision=args.revision,
                spent=args.spent,
            ),
        )
        return dict(
            after, revision=args.revision + 1, remaining=args.ceiling - args.spent
        )
