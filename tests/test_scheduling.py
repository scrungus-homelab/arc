"""Campaign admission, wake and cancellation boundaries with synthetic evidence."""

import os
import unittest
import uuid
from unittest.mock import patch

import test_controller as base
from arc_lab.controller.mcp import registry


class Permissions(unittest.TestCase):
    def test_scoped_readers_and_writes(self):
        registry.check("worker", "agents.list", {})
        for name, args in (
            ("campaign.capacity", {}),
            (
                "investigations.cancel",
                dict(id=1, expected_revision=1, reason="duplicate", request_id="x"),
            ),
            (
                "investigations.create",
                dict(title="a", body="b", wake_policy={}, request_id="x"),
            ),
            (
                "research.record_finding",
                dict(title="a", body="b", notify_mastermind=True, request_id="x"),
            ),
        ):
            with self.assertRaises(ValueError):
                registry.check("worker", name, args)
        for role in registry.VOTERS:
            registry.check(role, "campaign.capacity", {})


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Scheduling(unittest.TestCase):
    connection = base.Controller.connection
    change = base.Controller.change

    def setUp(self):
        from arc_lab.controller import scheduling, graph
        from arc_lab.controller.mcp import coordination

        base.Controller.setUp(self)
        self.s, self.g, self.m = scheduling, graph, coordination
        self.change("create")
        self.change("create", name="other")
        self.c = dict(
            name="demo",
            config={},
            approved=1,
            budget=1100,
            ceiling=1000,
            spent=0,
            desired="running",
        )
        self.p = dict(reserve=600, transport="mounted-v1")
        self.op = uuid.uuid4()
        self.t = dict(operation=self.op, campaign="demo", role="worker")
        self.db.execute(
            """INSERT INTO arc_work (operation,campaign,generation,state,lane,reserved_tokens,spec)
            VALUES (%s,'demo',1,'submitted','worker',600,'{}')""",
            (self.op,),
        )

    def add(self, title, c="demo", **kw):
        return self.g.add(
            self.db,
            c,
            dict(kind="investigation", title=title, body="scope", **kw),
            "mastermind",
        )

    def signal(self, seen=0, idle=False):
        return self.s.signals(self.db, self.c, seen, idle)

    def test_new_guidance_preempts_pending_goal_change(self):
        from arc_lab.controller import agenda

        self.db.execute("UPDATE arc_campaign SET mode='subscription' WHERE name='demo'")
        agenda.seed(self.db, "demo")
        self.g.node(
            self.db,
            "demo",
            "guidance",
            "New constraint",
            "Keep testing",
            author="operator",
        )
        with self.assertRaisesRegex(ValueError, "new direction"):
            with self.db.transaction():
                agenda.review(
                    self.db,
                    "demo",
                    self.op,
                    dict(revision=1, outcome="deferred", disposition="continue"),
                )
        self.assertEqual(agenda.read(self.db, "demo")["revision"], 1)

    def test_finish_goal_continues_under_existing_approval(self):
        from arc_lab.controller import agenda

        db = self.db
        db.execute(
            """UPDATE arc_campaign SET mode='subscription',approved=1,desired='running',
                      run_intent='running' WHERE name='demo'"""
        )
        agenda.seed(db, "demo")
        self.g.wake(db, self.c)
        evidence = self.g.node(
            db, "demo", "report", "Baseline", "Verified input", author="worker"
        )
        self.g.wake(db, self.c)
        approval = db.execute("SELECT * FROM arc_campaign WHERE name='demo'").fetchone()
        with db.transaction():
            agenda.review(
                db,
                "demo",
                self.op,
                dict(
                    revision=1,
                    outcome="achieved",
                    evidence=[evidence],
                    reason="Input passes",
                    disposition="continue",
                    question="Do partial updates reorder inputs?",
                    criterion="Check sorted order after insertion",
                    decision="Choose whether to sort",
                    novelty="Partial updates were never tested",
                    cost="one worker",
                    backlog=[
                        dict(
                            question="Can deletes invalidate ordering?",
                            criterion="Compare surviving rows",
                            decision="Choose deletion strategy",
                            novelty="Checks a different operation",
                            cost="one worker",
                        )
                    ],
                ),
            )
        db.execute(
            "UPDATE arc_work SET state='finished' WHERE operation=%s", (self.op,)
        )
        self.assertEqual(
            db.execute("SELECT * FROM arc_campaign WHERE name='demo'").fetchone(),
            approval,
        )
        self.assertEqual(self.s.choose(db, self.c, self.p)[0], "mastermind")
        self.assertEqual(agenda.read(db, "demo")["focus"], 2)
        statuses = {g["id"]: g["status"] for g in agenda.read(db, "demo")["goals"]}
        self.assertEqual(statuses, {1: "achieved", 2: "active", 3: "queued"})

    def test_shared_reservations_and_slot_downgrade(self):
        with patch.dict(os.environ, ARC_SUBSCRIPTION_SLOTS="2"):
            cap = self.s.capacity(self.db, self.c, self.p)
            self.assertEqual(cap["available"], 400)
            self.assertEqual(cap["inference"]["effective"], 2)
            self.assertEqual(self.s.reserve_amount(self.p, cap["available"], False), 400)
            self.assertEqual(self.s.reserve_amount(self.p, 1, True), 1)
            self.assertEqual(self.s.reserve_amount(self.p, 0, False), 0)
            self.assertEqual(
                self.s.capacity(self.db, dict(self.c, chat_reserved=120), self.p)[
                    "available"
                ],
                280,
            )
            self.assertEqual(
                self.s.limit(dict(self.c, config={"concurrency": 1}), self.p), 1
            )
        with patch.dict(os.environ, ARC_SUBSCRIPTION_SLOTS="1"):
            self.assertEqual(
                self.s.limit(dict(self.c, config={"concurrency": 2}), self.p), 1
            )
        self.db.execute("UPDATE arc_work SET state='unknown'")
        self.assertEqual(self.s.capacity(self.db, self.c, self.p)["reserved"], 600)
        self.assertIsNone(self.s.choose(self.db, self.c, self.p))

    def test_overlap_dependencies_snapshots_and_withdrawal(self):
        foreign = self.add("foreign", "other", targets=["table"])
        first = self.add("measure", targets=["table"])
        self.assertEqual(
            first,
            self.add(
                "MEASURE", targets=["table"], wake_policy={"on_completion": False}
            ),
        )
        second = self.add("follow", depends_on=[first], priority=100)
        self.assertEqual([r["id"] for r in self.s.ready(self.db, "demo")], [first])
        with self.assertRaises(ValueError):
            self.add("foreign ref", depends_on=[foreign])
        result = self.m.overlap(
            self.db, "demo", dict(title="unrelated", targets=["table"])
        )
        self.assertEqual([r["id"] for r in result["matches"]], [first])
        snapshot = self.m.frontier(self.db, "demo", {})["snapshot"]
        self.g.select(self.db, "demo", self.op, first)
        self.assertIn(
            "error", self.m.frontier(self.db, "demo", dict(snapshot=snapshot))
        )
        for key, revision, status in ((first, 2, "draining"), (second, 1, "cancelled")):
            cmd = dict(id=key, expected_revision=revision, reason="duplicate")
            self.assertEqual(self.m.cancel(self.db, self.t, cmd)[0]["status"], status)
            self.assertIn("error", self.m.cancel(self.db, self.t, cmd)[0])
        self.assertEqual(self.s.capacity(self.db, self.c, self.p)["reserved"], 600)
        self.assertTrue(self.s.agents(self.db, "demo")[0]["cancelling"])

    def test_provisional_escalation_coalescing_and_relevance(self):
        source = self.add("a")
        target = self.add("b")
        self.t.update(
            investigation=source,
            spec=dict(
                plan=dict(
                    id=source,
                    metadata=dict(
                        wake_policy=dict(early_escalations=["execution_blocked"])
                    ),
                )
            ),
        )

        def finding(category="execution_blocked", key=target):
            return self.m.escalate(
                self.db,
                self.t,
                dict(
                    title="finding",
                    body="test",
                    escalation=dict(
                        category=category, affects=[key], reason="shared input"
                    ),
                ),
                "worker",
            )[0]

        self.assertEqual(
            finding("invalidated_assumption")["attention"], "category disabled"
        )
        self.assertIsNone(self.signal())
        with self.assertRaises(ValueError):
            finding(key=self.add("foreign", "other"))
        event = finding()
        self.assertEqual(event["status"], "provisional")
        self.assertEqual(finding()["attention"], "already requested")
        self.assertEqual(self.signal()["id"], event["id"])
        self.db.execute(
            "UPDATE arc_frontier SET status='completed' WHERE id=%s", (target,)
        )
        self.assertIsNone(self.signal())
        self.assertEqual(finding()["attention"], "no active target")
        for _ in range(2):
            self.g.node(self.db, "demo", "report", "report", "done", author="worker")
        self.assertIsNotNone(self.signal())
        seen = self.g.wake(self.db, self.c)["seen"]
        self.assertIsNone(self.signal(seen, True))
        self.g.node(
            self.db, "demo", "decision", "decision", "plan", author="mastermind"
        )
        self.assertIsNone(self.signal(seen, True))

    def test_challenges_require_current_link(self):
        claim = self.g.node(
            self.db, "demo", "knowledge_ref", "fact", "claim", author="worker"
        )
        event = self.g.node(
            self.db,
            "demo",
            "control",
            "review",
            "contested",
            author="worker",
            metadata=dict(challenge=claim),
        )
        self.assertIsNone(self.signal())
        key = self.add("a")
        self.g.edge(self.db, "demo", key, claim, "uses")
        self.g.select(self.db, "demo", self.op, key)
        self.assertEqual(self.signal()["id"], event)
        self.db.execute("UPDATE arc_frontier SET status='completed'")
        self.assertIsNone(self.signal())

    def test_analist_limit_and_independent_worker(self):
        first = self.add("review", priority=100)
        second = self.add("review again", priority=100)
        worker = self.add("data")
        for task in (first, second):
            self.db.execute(
                "INSERT INTO arc_method_task VALUES ('demo',%s,1,'analist')", (task,)
            )
        self.g.select(self.db, "demo", self.op, first)
        self.db.execute("UPDATE arc_work SET lane='analist'")
        self.assertEqual([r["id"] for r in self.s.ready(self.db, "demo")], [worker])
        self.db.execute("UPDATE arc_work SET state='finished'")
        self.assertEqual(self.s.ready(self.db, "demo")[0]["id"], second)

    def test_concurrency_configuration(self):
        data = dict(objective="test", model="fixture")
        for setting in (1, 2, "auto"):
            cfg = self.control.config(dict(data, concurrency=setting))
            self.assertEqual(cfg.get("concurrency", "auto"), setting)
        for setting in (True, 0, 3, 1.5, None, "2"):
            with self.assertRaises(ValueError):
                self.control.config(dict(data, concurrency=setting))

    def test_integration_uses_current_base_and_requires_fresh_changes(self):
        from arc_lab.controller import live, storage

        key = self.g.node(
            self.db,
            "demo",
            "implementation",
            "sort",
            "sort",
            author="worker",
            evidence=storage.store(
                self.db, storage.encode(dict(base="old", changes={"table": "stale"}))
            ),
        )
        task = self.add("combine", expected_output="integration", combine=[key])
        w = dict(
            operation=self.op,
            campaign="demo",
            spec=dict(
                snapshot=dict(base="new", files={"table": "current"}),
                live=dict(reserve=600, paths=["table"]),
                revision=1,
            ),
        )
        with patch.object(live.knowledge, "context", return_value={}):
            live.assign(self.db, w, self.c, task)
        self.assertEqual(w["spec"]["integration_sources"], [key])
        self.assertNotIn("workspace", w["spec"])
        live.candidate(self.db, w, 1, dict(value=dict(changes={})))
        self.assertNotIn("implementation", w["spec"])
        report = self.g.node(
            self.db,
            "demo",
            "report",
            "merged",
            "merged",
            author="worker",
            operation=self.op,
        )
        live.candidate(
            self.db, w, report, dict(value=dict(changes={"table": "integrated"}))
        )
        record = self.g.artifact(self.db, "demo", w["spec"]["implementation"])
        self.assertEqual(record, dict(base="new", changes={"table": "integrated"}))
        self.assertIsNone(
            self.db.execute("SELECT 1 FROM arc_node WHERE kind='acceptance'").fetchone()
        )

    def test_batch_and_idle_fallback(self):
        from psycopg.types.json import Jsonb

        policy = dict(batch="set")
        keys = [self.add(str(i), wake_policy=policy) for i in range(10)]
        self.db.execute(
            "UPDATE arc_work SET spec=%s",
            (Jsonb(dict(plan=dict(metadata=dict(wake_policy=policy)))),),
        )
        for n, key in enumerate(keys):
            self.g.node(
                self.db,
                "demo",
                "report",
                "report",
                "done",
                author="worker",
                operation=self.op,
            )
            self.assertIsNone(self.signal())
            self.db.execute(
                "UPDATE arc_frontier SET status=%s WHERE id=%s",
                ("completed" if n else "failed", key),
            )
            self.g.batch_review(self.db, "demo", key)
        self.assertIsNotNone(self.signal())
        seen = self.g.wake(self.db, self.c)["seen"]
        self.assertIsNone(self.signal(seen, True))
        self.db.execute(
            "UPDATE arc_work SET spec=%s",
            (
                Jsonb(
                    dict(
                        plan=dict(metadata=dict(wake_policy=dict(on_completion=False)))
                    )
                ),
            ),
        )
        self.g.node(
            self.db,
            "demo",
            "report",
            "report",
            "done",
            author="worker",
            operation=self.op,
        )
        self.assertIsNone(self.signal(seen))
        self.assertIsNotNone(self.signal(seen, True))

    def test_two_claims_and_priority_change(self):
        from concurrent.futures import ThreadPoolExecutor
        from arc_lab.controller.mcp import operations

        task = self.add("shared task")
        other = uuid.uuid4()
        self.db.execute(
            """INSERT INTO arc_work(operation,campaign,generation,state,lane,spec)
            VALUES (%s,'demo',1,'reserved','worker','{}')""",
            (other,),
        )
        claimant, editor = self.connection(), self.connection()
        with ThreadPoolExecutor(max_workers=2) as pool:
            with self.db.transaction():
                first = self.g.select(self.db, "demo", self.op, task)
                competing = pool.submit(self.g.select, claimant, "demo", other, task)
                update = pool.submit(
                    operations.mutate,
                    editor,
                    dict(self.t, role="mastermind"),
                    "investigations.reprioritise",
                    dict(id=task, expected_revision=1, priority=99),
                )
            self.assertIsNone(competing.result(timeout=5))
            self.assertIn("error", update.result(timeout=5)[0])
        self.assertEqual(first["id"], task)
        item = self.m.frontier(self.db, "demo", {})["items"][0]
        self.assertEqual(
            (item["owner"], item["revision"], item["priority"]), (str(self.op), 2, 0)
        )

    def test_five_assignments_and_prerequisites(self):
        a = self.add("report", expected_output="report")
        b = self.add("patch", expected_output="implementation")
        follow = self.add(
            "experiment", expected_output="experiment", depends_on=[a, b], priority=100
        )
        self.add(
            "repeat",
            expected_output="replication",
            replicates=follow,
            reason="independent result",
        )
        impl = self.g.node(
            self.db, "demo", "implementation", "patch", "patch", author="worker"
        )
        self.add("combine", expected_output="integration", combine=[impl])
        self.assertEqual(len(self.m.frontier(self.db, "demo", {})["items"]), 5)
        self.assertEqual([x["id"] for x in self.s.ready(self.db, "demo")], [a, b])
        self.db.execute(
            "UPDATE arc_frontier SET status='completed',revision=revision+1 WHERE id=%s",
            (a,),
        )
        self.assertNotIn(follow, [x["id"] for x in self.s.ready(self.db, "demo")])
        self.db.execute(
            "UPDATE arc_frontier SET status='failed',revision=revision+1 WHERE id=%s",
            (b,),
        )
        rows = self.m.frontier(self.db, "demo", {})["items"]
        self.assertEqual(next(x for x in rows if x["id"] == follow)["blocked_by"], [b])
        self.assertIsNone(self.g.select(self.db, "demo", self.op, follow))
        with self.assertRaises(ValueError):
            self.add("cycle", depends_on=[follow + 100])
        self.db.execute(
            "UPDATE arc_frontier SET status='completed',revision=revision+1 WHERE id=%s",
            (b,),
        )
        self.assertEqual(self.s.ready(self.db, "demo")[0]["id"], follow)

    def test_only_an_isolated_settled_repeat_can_precede_review(self):
        from psycopg.types.json import Jsonb
        from arc_lab.controller import agenda, evolution

        db = self.db
        db.execute("UPDATE arc_campaign SET mode='subscription' WHERE name='demo'")
        agenda.seed(db, "demo")
        self.c.update(intent_epoch=1, config=dict(concurrency=1))
        spec = dict(
            revision=1, intent_epoch=1, methodology="analist", agenda=agenda.pin(db, "demo"),
            live=dict(knowledge=dict(methodology_turns=2)),
            snapshot=dict(main="main", base="base"),
        )
        db.execute("UPDATE arc_work SET state='finished',spec=%s", (Jsonb(spec),))
        db.execute("""INSERT INTO arc_upstream(campaign,observed,integrated,research,package_changed)
                    VALUES ('demo','main','main','base',false)""")
        for role in ("mastermind", "worker"):
            db.execute("""INSERT INTO arc_turn(operation,role,slot,spec,state,job_uid,receipt)
                        VALUES (%s,%s,'subscription','{}','finished','test','{}')""", (self.op, role))
        ref = self.g.node(db, "demo", "finding", "Test", "Uncertain", author="worker")
        self.g.wake(db, self.c)
        work = dict(self.t, spec=spec)
        self.g.node(db, "demo", "decision", "Review", "", author="mastermind",
                    operation=self.op, status="finished")
        self.assertTrue(evolution.commission(db, work, "analist", ref, "Review", "Review method"))
        review = self.g.select(db, "demo", self.op)
        db.execute("UPDATE arc_frontier SET status='completed' WHERE id=%s", (review["id"],))
        report = self.g.node(db, "demo", "report", "Review", "", author="analist",
                             operation=self.op, status="finished")
        self.assertTrue(evolution.commission(db, work, "replication", ref, "Repeat", "Check method"))

        def choose(connection=db, **changes):
            return self.s.choose(connection, dict(self.c, **changes), self.p)

        for connection in (db, self.connection()):
            choice = choose(connection)
            self.assertEqual(choice[0], "worker")
            self.assertEqual(choice[4]["deferred_report"], report)
            self.assertEqual(choice[4]["seen"], ref)
        with patch.dict(os.environ, ARC_SUBSCRIPTION_SLOTS="2"):
            self.assertEqual(choose(config=dict(concurrency=2))[0], "mastermind")
        self.assertEqual(choose(intent_epoch=2)[0], "mastermind")
        self.assertEqual(choose(spent=999)[0], "mastermind")
        for change in (
            "UPDATE arc_work SET state='failed'",
            "UPDATE arc_turn SET state='failed' WHERE role='worker'",
            "UPDATE arc_method_task SET approval=2 WHERE purpose='replication'",
            "UPDATE arc_frontier SET cancellation='withdrawn' WHERE status='queued'",
            "UPDATE arc_agenda SET revision=revision+1",
            "UPDATE arc_upstream SET research='new'",
            "DELETE FROM arc_edge WHERE source IN (SELECT id FROM arc_frontier WHERE status='queued')",
            # An older competing result behind the most recent signal.
            "UPDATE arc_cursor SET seen=0",
        ):
            with self.subTest(change=change), db.transaction(force_rollback=True):
                db.execute(change)
                self.assertEqual(choose()[0], "mastermind")
        for kind, author in (
            ("guidance", "operator"), ("briefing", "analist"),
            ("control", "operator"), ("constraint", "controller"),
            ("evaluation", "evaluator"), ("finding", "worker"),
        ):
            with self.subTest(kind=kind), db.transaction(force_rollback=True):
                self.g.node(db, "demo", kind, "Review", "", author=author)
                self.assertEqual(choose()[0], "mastermind")
        # The cursor is still behind both reports once the repeat settles.
        repeat = choose()[1]
        with db.transaction(force_rollback=True):
            db.execute("UPDATE arc_frontier SET status='active' WHERE id=%s", (repeat,))
            pinned = dict(spec, planner=str(self.op), turn_reserve=600, plan=dict(id=repeat))
            pinned["methodology"] = "replication"
            self.assertTrue(self.s.repeat_current(db, self.c, pinned))
            self.g.node(db, "demo", "guidance", "Wait", "Review first", author="operator")
            self.assertFalse(self.s.repeat_current(db, self.c, pinned))
        db.execute("UPDATE arc_frontier SET status='completed' WHERE id=%s", (repeat,))
        self.g.node(db, "demo", "report", "Repeat", "Evidence", author="worker")
        self.assertEqual(choose()[0], "mastermind")

    def test_events_during_planning_survive_restart(self):
        self.db.execute("UPDATE arc_work SET lane='mastermind'")
        self.g.wake(self.db, self.c)
        for title in ("one", "two"):
            self.g.node(self.db, "demo", "guidance", title, "review", author="operator")
            self.g.node(self.db, "demo", "finding", title, "progress", author="worker")
        self.assertIsNone(self.s.choose(self.db, self.c, self.p))
        self.db.execute("UPDATE arc_work SET state='finished'")
        restarted = self.connection()
        self.assertEqual(self.s.choose(restarted, self.c, self.p)[0], "mastermind")
        self.g.wake(restarted, self.c)
        self.assertIsNone(self.s.choose(self.db, self.c, self.p))
