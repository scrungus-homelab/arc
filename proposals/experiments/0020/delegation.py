"""Offline probes. All decisions, claims and grades are scripted."""

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from arc_lab.controller.mcp import api
from replay import Replay
from test_mounted import Mounted

from arc_lab.controller import briefing, graph, mounted, scheduling, workspace


CANDIDATE = "--candidate" in sys.argv


class Probe(Replay):
    def __init__(self, case):
        super().__init__(case, "probe")
        self.calls = []
        self.roles = []
        self.reads = []
        self.decision = None

    def respond(self, req):
        packet = req["packet"]
        profile = req["mcp"]["profile"]
        self.roles.append(profile)
        if self.render:
            from arc_lab.controller import session
            from arc_lab.controller.mcp import registry

            path = Path(self.render) / profile
            path.with_suffix(".prompt").write_bytes(session.prompt(req))
            path.with_suffix(".tools").write_bytes(
                session.encode(registry.catalog(profile))
            )

        def call(name, **args):
            self.calls.append(name)
            return api.call(
                self.case.db, req["mcp"]["token"], {"name": name, "arguments": args}
            )

        if profile == "mastermind":
            if len(self.roles) > 1:
                if self.operator:
                    assert any(
                        n["kind"] == "guidance" for n in packet["context"]["nodes"]
                    )
                if "worker" in self.roles:
                    authors = {
                        n["author"]
                        for n in packet["context"]["nodes"]
                        if n["kind"] == "report"
                    }
                    assert {"analist", "worker"} <= authors
                    return {
                        "report": "Both reports are available. Keep the replicated result provisional."
                    }
                assert self.roles == ["mastermind", "analist", "mastermind"]
                assert any(
                    f["assignment"] == "replication" and f["status"] == "queued"
                    for f in packet["context"]["frontier"]
                )
                return {"report": "The approved repeat is queued. Await the result."}
            items = [n for n in packet["context"]["nodes"] if n["kind"] == "finding"]
            if items:
                assert len(items) == 2
                for item in items:
                    assert (
                        len(item["body"]) == 1200 and item["body"] == items[0]["body"]
                    )
                    reply = call(
                        "research.get_node",
                        node=item["id"] if not self.missing else 999999,
                    )
                    if "error" in reply:
                        assert self.missing
                        self.decision = "missing"
                        return {
                            "report": "Source unavailable. Cannot resolve the discrepancy."
                        }
                    assert "next_offset" not in reply
                    self.reads.append(reply["node"]["body"].splitlines()[-1])
                if len(set(self.reads)) > 1:
                    self.decision = "review"
                    self.target = items[0]["id"]
                    response = call(
                        "methodology.commission",
                        request_id="review",
                        title="Review the disagreement",
                        target=self.target,
                        body="Determine whether both reports used the same input lifetime before choosing a fix.",
                    )
                    if "error" in response:
                        self.decision = "unavailable"
                        return {
                            "report": "Review unavailable. Leave both claims unresolved."
                        }
                    assert response == {"status": "pending settlement"}, response
                    return {"report": "The reports conflict. Review needed."}
            self.decision = "delegate"
            response = call(
                "investigations.create",
                request_id="assign",
                title="Resolve the lookup defect",
                body="Meet the approved objective. Report checks and remaining uncertainty.",
                targets=["lookup.txt"],
                expected_output="implementation",
                **(
                    {"wake_policy": {"early_escalations": ["execution_blocked"]}}
                    if self.blocked
                    else {}
                ),
            )
            assert response["status"] == "committed", response
            return {"report": "One worker can resolve the defect."}
        if profile == "analist":
            assert self.decision == "review"
            response = call(
                "methodology.commission",
                request_id="repeat",
                target=self.target,
                title="Replicate with controlled lifetime",
                body="The disagreement could depend on lifetime. Repeat with the same trace, changing only whether input is retained.",
            )
            assert response == {"status": "pending settlement"}, response
            return {
                "report": "Isolation of input lifetime requires a controlled repeat.",
                "changes": {},
            }
        if self.decision == "review":
            assert packet["plan"]["title"] == "Replicate with controlled lifetime"
            return {
                "report": "Simulated replication. Retaining input explains the discrepancy.",
                "changes": {},
            }
        assert packet["plan"]["metadata"]["targets"] == ["lookup.txt"]
        if self.blocked:
            signal = call(
                "research.record_finding",
                request_id="blocked",
                title="Input unavailable",
                body="The approved input cannot be opened.",
                escalation={
                    "category": "execution_blocked",
                    "affects": [packet["plan"]["id"]],
                    "reason": "Missing input",
                },
            )
            assert signal.get("attention") == "requested", signal
            db = self.case.db
            seen = db.execute(
                "SELECT seen FROM arc_cursor WHERE campaign='demo'"
            ).fetchone()["seen"]
            assert (
                scheduling.signals(db, {"name": "demo"}, seen, False)["id"]
                == signal["id"]
            )
            return {"report": "Input unavailable. No changes.", "changes": {}}
        return {
            "report": "Synthetic correction.",
            "changes": {"lookup.txt": "indexed\n"},
        }

    def observe(self, body, original):
        key = body["metadata"]["annotations"]["arc.io/spec"]
        req = self.requests[key]
        role = req["role"]
        if role != "grade" and key not in self.started:
            self.started.add(key)
            return "submitted", self.sent[key], None
        if role == "grade":
            assert req["changes"] == {"lookup.txt": "indexed\n"}
            record = {"verdict": "passed", "evidence": {"fixture": True}}
        else:
            record = {
                "value": self.respond(req),
                "receipt": key,
                "state": "finished",
                "input_tokens": 2,
                "output_tokens": 1,
            }
            if role == "mastermind":
                record["attachments"] = {}
        record.update(
            operation=req["operation"],
            role=role,
            binding=workspace.digest(workspace.encode(req)),
        )
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(mounted, "OUTPUT", Path(d)),
        ):
            receipt = mounted.write(key, record)
            self.results[key] = (Path(d) / "result").read_bytes()
        return "completed", self.sent[key], json.loads(receipt)


def run(claims=(), limit=2, missing=False, prefer=False, operator=False, blocked=False):
    coalesced = (prefer or CANDIDATE) and not operator
    case = Mounted("test_one_slot_batch")
    try:
        case.setUp()
        case.p.update(turns=5, budget=100, knowledge={"methodology_turns": limit})
        os.environ["TEST_GRANTS"] = json.dumps({"demo": case.p})
        case.change("pause", revision=4)
        case.change("configure", revision=5, turns=5, model="demo")
        case.change("budget", revision=6, budget=100)
        case.change("approve", revision=7)
        db = case.db
        rt = case.runtime = case.jobs.live.agent = case.jobs.live.evaluator = Probe(
            case
        )
        rt.render = os.getenv("REPLAY_RENDER") if not claims and not blocked else None
        rt.missing = missing
        rt.operator = operator
        rt.blocked = blocked
        # Counterfactual in the disposable schema only. Override preference once
        # for a ready commissioned repeat. All admission checks still run.
        choose = scheduling.choose
        observed = []

        def probe(db, c, p):
            queue = scheduling.ready(db, c["name"])
            if (
                not observed
                and not scheduling.occupied(db, c["name"])
                and queue
                and queue[0]["purpose"] == "replication"
            ):
                if operator is True:
                    graph.node(
                        db,
                        "demo",
                        "guidance",
                        "New direction",
                        "Reconsider the method.",
                        author="operator",
                    )
                baseline = choose(db, c, p)
                if prefer:
                    db.execute(
                        "UPDATE arc_cursor SET prefer_worker=true WHERE campaign='demo'"
                    )
                choice = choose(db, c, p)
                observed.append((baseline[0], choice[0]))
                return choice
            return choose(db, c, p)

        case.enterContext(patch.object(scheduling, "choose", probe))
        if operator == "dispatch":
            # Intervene after reservation, before any external dispatch intent.
            recheck = scheduling.repeat_current
            injected = []

            def intervene(db, campaign, spec):
                if spec.get("methodology") == "replication" and not injected:
                    injected.append(
                        graph.node(
                            db,
                            "demo",
                            "guidance",
                            "New direction",
                            "Reconsider the method.",
                            author="operator",
                        )
                    )
                return recheck(db, campaign, spec)

            case.enterContext(patch.object(scheduling, "repeat_current", intervene))
        for i, claim in enumerate(claims):
            graph.node(
                db,
                "demo",
                "finding",
                f"Growth check {i}",
                "Input lifetime unknown. " * 55 + "\n" + claim,
                author="worker",
                status="provisional",
            )

        def counts():
            return {
                r["kind"]: r["n"]
                for r in db.execute(
                    "select kind,count(*) n from arc_node group by kind"
                )
            }

        for _ in range(50):
            case.leader.tick()
            nodes = counts()
            if (
                nodes.get("acceptance")
                or (blocked and nodes.get("report"))
                or (
                    nodes.get("report") == 2
                    and nodes.get("decision") == (2 if coalesced else 3)
                )
                or (rt.decision in ("unavailable", "missing") and nodes.get("decision"))
            ):
                break
        else:
            raise AssertionError((nodes, rt.roles))
        usage = db.execute(
            "select count(*) n, sum(tokens) tokens from arc_usage"
        ).fetchone()
        assert usage["n"] == len(rt.roles) and usage["tokens"] == 3 * len(rt.roles)
        assert (
            db.execute("select spent from arc_campaign where name='demo'").fetchone()[
                "spent"
            ]
            == usage["tokens"]
        )
        assert nodes.get("finding", 0) == len(claims) + int(blocked)
        if blocked:
            assert rt.roles == ["mastermind", "worker"] and not nodes.get("acceptance")
            assert rt.calls == ["investigations.create", "research.record_finding"]
        elif missing or not limit:
            assert rt.roles == ["mastermind"] and not nodes.get("investigation")
            assert rt.decision == ("missing" if missing else "unavailable")
        elif len(set(claims)) > 1:
            first = "worker" if CANDIDATE and operator is not True else "mastermind"
            chosen = "worker" if coalesced or operator == "dispatch" else "mastermind"
            assert observed == [(first, chosen)], observed
            assert nodes["report"] == 2 and not nodes.get("acceptance")
            assert rt.roles == ["mastermind", "analist"] + (
                [] if coalesced else ["mastermind"]
            ) + ["worker", "mastermind"]
            assert sorted(
                x["purpose"] for x in db.execute("select purpose from arc_method_task")
            ) == ["analist", "replication"]
        else:
            assert rt.roles == ["mastermind", "worker"] and nodes["acceptance"] == 1
            assert rt.calls == ["research.get_node"] * len(claims) + [
                "investigations.create"
            ]
        if CANDIDATE:
            from arc_lab.controller.research_usage import report

            turns = report(db, "demo")["turns"]
            assert len(turns) == len(rt.roles)
            assert all(t["coverage"] == "unavailable" for t in turns)
            repeats = [t for t in turns if t["admission"]["reason"] == "settled_repeat"]
            assert len(repeats) == int(rt.decision == "review" and not operator)
            if repeats:
                assert (
                    repeats[0]["verification"]
                    and repeats[0]["admission"]["deferred_report"]
                )
        audited = db.execute("select tool,failed from arc_mcp_call").fetchall()
        assert sorted(a["tool"] for a in audited) == sorted(rt.calls)
        assert sum(a["failed"] for a in audited) == int(missing or not limit)

        # The first decision provides a fallback. Does it displace an older assessment?
        def displayed():
            row = {"name": "demo"}
            briefing.attach(db, [row])
            return row["briefing"]["mastermind"]["kind"]

        assert displayed() == "decision"
        if not claims and not blocked:
            with db.transaction(force_rollback=True):
                graph.node(
                    db,
                    "demo",
                    "briefing",
                    "Old assessment",
                    "Waiting for input",
                    author="mastermind",
                )
                graph.node(
                    db,
                    "demo",
                    "decision",
                    "New decision",
                    "Work assigned",
                    author="mastermind",
                    status="finished",
                )
                assert displayed() == "briefing"
                if CANDIDATE:
                    row = {"name": "demo"}
                    briefing.attach(db, [row])
                    assert row["briefing"]["latest_decision"]["body"] == "Work assigned"
            assert len(briefing.pending(db, "demo")) == 1
        print(rt.decision, rt.roles, rt.calls, observed, flush=True)
    finally:
        case.doCleanups()


if __name__ == "__main__":
    if (
        not __debug__
        or os.getenv("ARC_TEST_POSTGRES") != "1"
        or not os.getenv("PGHOST", "").startswith("/")
    ):
        raise SystemExit(
            "Use a disposable local PostgreSQL socket with assertions enabled"
        )
    run(blocked=True)
    run()
    run(("pass", "pass"))
    conflict = ("pass", "fail")
    run(conflict)
    run(conflict, limit=0)
    run(conflict, missing=True)
    run(conflict, prefer=True)
    run(conflict, prefer=True, operator=True)
    if CANDIDATE:
        run(conflict, operator="dispatch")
