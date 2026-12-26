"""Operator-only recovery of a settled, over-reservation single-trial plan."""

import argparse
import os
from uuid import UUID

from arc_lab.controller import agenda, dispatch, enrollment, live, mounted, storage


def require(condition):
    if not condition:
        raise ValueError("original plan or allowance cannot be verified")


def verified(db, name, op, turn):
    role = turn["role"]
    require(turn["state"] == "finished" and turn["job_uid"])
    req, recovered = dispatch.restore(db, op, role, turn["spec"], turn["job_uid"])
    row, _, _, raw = recovered
    require(row["state"] == "collected" and row["job_uid"] and raw)
    receipt = mounted.check_result(
        req,
        row["manifest"],
        dict(binding=row["manifest"], result=row["result"], size=len(raw)),
        raw,
    )
    receipt.pop("attachments", None)
    charge = db.execute(
        "SELECT * FROM arc_usage WHERE campaign=%s AND operation=%s",
        (name, op + ":" + role),
    ).fetchone()
    require(
        charge
        and charge["receipt"] == receipt == turn["receipt"]
        and receipt["state"] == "finished"
        and charge["tokens"] == receipt["input_tokens"] + receipt["output_tokens"]
    )
    return charge["tokens"], receipt


def resume(db, args):
    op = str(UUID(args.operation))
    name = args.name
    grading = args.reserve == 0
    role = "worker" if grading else "mastermind"
    refs = enrollment.verify(name)
    with db.transaction():
        db.execute("SELECT generation FROM arc_version FOR UPDATE")
        c = db.execute(
            "SELECT * FROM arc_campaign WHERE name=%s FOR NO KEY UPDATE", (name,)
        ).fetchone()
        w = db.execute(
            "SELECT * FROM arc_work WHERE campaign=%s AND operation=%s FOR NO KEY UPDATE",
            (name, op),
        ).fetchone()
        require(w and c and w["state"] == "failed" and not w["evidence"])
        spec = w["spec"]
        p = live.policy(c)
        prior = spec.get("resumed_plan")
        reserve = spec["live"]["reserve"]
        overrun = max(0, -live.remaining(c))
        require(args.acknowledge_overrun == overrun)
        if prior is not None:
            require(grading and 0 < reserve <= p["reserve"])
            audit = db.execute(
                """SELECT changes FROM arc_audit WHERE request=%s AND campaign=%s
                AND action='resume-plan'""",
                ("resume-plan/" + op, name),
            ).fetchone()
            require(
                audit
                and audit["changes"]
                == dict(
                    role="mastermind",
                    operation=op,
                    node=args.node,
                    policy=args.policy,
                    revision=args.revision - 2,
                    receipt=prior["receipt"],
                    before=dict(desired="paused", reserve=p["reserve"]),
                    after=dict(desired="running", reserve=reserve),
                )
            )
        else:
            require(reserve == p["reserve"])
        require(
            c["revision"] == args.revision
            and c["desired"] == "paused"
            and c["activity"] == "blocked"
            and agenda.current(db, c["name"], spec)
            and c["approved"] == spec["revision"]
            and c["unknowns"] == c["waived_unknowns"]
            and c["blockers"] == [op + " " + role + " failed or exceeded reservation"]
            and dict(p, reserve=reserve) == spec["live"]
            and spec["config"] == c["config"]
            and spec["framework"] == os.environ["ARC_RELEASE"]
            and p["transport"] == "mounted-v1"
            and c["approval_binding"] == storage.approval_digest(p) == args.policy
            and ("plan" in spec) == grading
            and "implementation" not in spec
            and refs["repository"] == c["repository"]
            and refs["research"] == spec["snapshot"]["base"]
            and refs["main"] == spec["snapshot"]["main"]
            and (grading or 0 < args.reserve <= min(p["reserve"], live.remaining(c)))
        )
        require(
            not db.execute(
                """SELECT 1 FROM arc_work WHERE campaign=%s AND operation<>%s
               AND (state NOT IN ('finished','failed') OR spec->>'revision'=%s)
               UNION ALL SELECT 1 FROM arc_review WHERE operation=%s
               UNION ALL SELECT 1 FROM arc_workspace WHERE operation=%s AND role NOT IN ('mastermind',%s)
               UNION ALL SELECT 1 FROM arc_turn WHERE slot IN ('subscription','subscription:2') AND state IN
               ('unknown','dispatching','submitted')""",
                (name, op, str(c["approved"]), op, op, role),
            ).fetchone()
        )
        turns = db.execute(
            "SELECT * FROM arc_turn WHERE operation=%s", (op,)
        ).fetchall()
        require({t["role"] for t in turns} == {"mastermind", role})
        verified_turns = {t["role"]: verified(db, name, op, t) for t in turns}
        tokens, receipt = verified_turns[role]
        require(
            tokens > reserve
            and c["spent"] >= sum(x[0] for x in verified_turns.values())
        )
        if grading:
            planner, original = verified_turns["mastermind"]
            if prior is None:
                require(planner <= p["reserve"])
            else:
                require(
                    planner > p["reserve"]
                    and prior
                    == dict(original_reserve=p["reserve"], receipt=original["receipt"])
                    and reserve <= live.remaining(c) + tokens
                )
            report = db.execute(
                """SELECT id FROM arc_node WHERE campaign=%s AND operation=%s
               AND kind='report' AND author='worker'""",
                (name, op),
            ).fetchall()
            require(len(report) == 1 and spec["plan"]["id"] == args.node)
            require(
                db.execute(
                    """UPDATE arc_frontier SET status='active',revision=revision+1
              WHERE campaign=%s AND id=%s AND operation=%s AND status='failed' RETURNING id""",
                    (name, args.node, op),
                ).fetchone()
            )
            live.candidate(db, w, report[0]["id"], receipt)
            require("implementation" in spec)
        else:
            require(
                db.execute(
                    """SELECT 1 FROM arc_node n JOIN arc_frontier f USING(campaign,id)
                   WHERE n.campaign=%s AND n.operation=%s AND n.author='mastermind'
                   AND n.id=%s AND f.status='queued' FOR UPDATE OF f""",
                    (name, op, args.node),
                ).fetchone()
            )
            spec["resumed_plan"] = dict(
                original_reserve=p["reserve"], receipt=receipt["receipt"]
            )
            spec["live"] = dict(p, reserve=args.reserve)
            spec["turn_reserve"] = args.reserve
        db.execute(
            "UPDATE arc_work SET state='reserved',reserved_tokens=0,lane='grade',updated=now() WHERE operation=%s",
            (op,),
        )
        db.execute(
            """UPDATE arc_campaign SET blockers='[]',desired='running',activity='reserved',
               revision=revision+1,updated=now() WHERE name=%s""",
            (name,),
        )
        if not grading:
            live.assign(db, w, dict(c, desired="running"), args.node)
        require(spec.get("plan", {}).get("id") == args.node)
        require(
            db.execute(
                "SELECT state FROM arc_work WHERE operation=%s", (op,)
            ).fetchone()["state"]
            == "reserved"
        )
        storage.audit(
            db,
            ("resume-grade/" if grading else "resume-plan/") + op,
            name,
            "resume-plan",
            "operator",
            "",
            dict(
                role=role,
                operation=op,
                node=args.node,
                policy=args.policy,
                revision=args.revision,
                receipt=receipt["receipt"],
                before=dict(desired="paused", reserve=reserve),
                **({"overrun": overrun} if overrun else {}),
                after=dict(desired="running", reserve=args.reserve),
            ),
        )
    return op


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit the audited transition. Default rolls back.",
    )
    parser.add_argument("--acknowledge-overrun", type=int, default=0)
    for key in ("revision", "node", "reserve"):
        parser.add_argument("--" + key, required=True, type=int)
    for key in ("operation", "policy"):
        parser.add_argument("--" + key, required=True)
    args = parser.parse_args()
    with storage.connect() as db, db.transaction(force_rollback=not args.apply):
        operation = resume(db, args)
    print("Committed" if args.apply else "Dry run rolled back", operation)


if __name__ == "__main__":
    main()


def reconcile_conclusions(db):
    """Finalize proven historical conclusions without scheduling another turn."""
    candidates = db.execute("""
        SELECT w.* FROM arc_work w JOIN arc_campaign c ON c.name=w.campaign
        WHERE w.state='failed' AND w.lane='mastermind' AND w.evidence IS NULL
        AND c.desired='paused' AND c.activity='blocked'
        AND c.approved::text=w.spec->>'revision'
        AND c.unknowns=c.waived_unknowns
        AND c.blockers=jsonb_build_array(w.operation::text || ' mastermind failed or exceeded reservation')
        AND NOT (w.spec ?| array['plan','implementation','promotion'])
        AND EXISTS (SELECT FROM arc_node WHERE operation=w.operation AND campaign=c.name
                    AND author='mastermind' AND kind='conclusion')
        AND NOT EXISTS (SELECT FROM arc_work s WHERE s.campaign=c.name AND s.operation<>w.operation
                        AND (s.state NOT IN ('finished','failed') OR s.updated>=w.updated))
        AND NOT EXISTS (SELECT FROM arc_review WHERE operation=w.operation)
        AND NOT EXISTS (SELECT FROM arc_workspace WHERE operation=w.operation AND role<>'mastermind')
        FOR NO KEY UPDATE OF c,w""").fetchall()
    for w in candidates:
        name, op = w["campaign"], str(w["operation"])
        c = db.execute("SELECT * FROM arc_campaign WHERE name=%s", (name,)).fetchone()
        turns = db.execute("SELECT * FROM arc_turn WHERE operation=%s", (op,)).fetchall()
        if len(turns) != 1 or turns[0]["role"] != "mastermind":
            continue
        try:
            with db.transaction():
                tokens, _ = verified(db, name, op, turns[0])
                require(c["spent"] >= tokens > w["spec"]["live"]["reserve"])
                require(w["spec"]["snapshot"]["base"])
        except (ValueError, KeyError, TypeError):
            continue
        if not db.execute(
            """UPDATE arc_cursor SET concluded=true WHERE campaign=%s AND approval=%s
               AND NOT concluded RETURNING campaign""", (name, c["approved"])
        ).fetchone():
            continue
        live.finish(
            db,
            w,
            c,
            dict(head=w["spec"]["snapshot"]["base"], idle=True),
            historical=True,
        )
        db.execute("UPDATE arc_campaign SET blockers='[]',run_intent='paused' WHERE name=%s", (name,))
        storage.audit(db, "conclusion/" + op, name, "reconcile-conclusion", "migration",
                      "Verified settled planner conclusion", dict(operation=op, tokens=tokens))
