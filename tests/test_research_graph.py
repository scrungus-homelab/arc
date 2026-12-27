"""Research control-plane boundaries and event delivery with real PostgreSQL."""

import importlib.util
import json
import os
import unittest
import uuid

import test_controller as base


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Graph(unittest.TestCase):
    connection = base.Controller.connection
    change = base.Controller.change

    def setUp(self):
        from arc_lab.controller import graph

        self.graph = graph
        base.Controller.setUp(self)
        self.change("create")
        self.change("create", name="other")

    def command(self, action, **extra):
        return self.graph.command(
            self.db,
            dict(
                campaign="demo",
                action=action,
                title="Investigate",
                body="Explanation",
                request=str(uuid.uuid4()),
            )
            | extra,
            "test",
        )

    def test_import_without_objective(self):
        self.db.execute("UPDATE arc_campaign SET config='{}' WHERE name='demo'")
        page = self.graph.view(self.db, "demo")
        self.assertIsNone(page["objective"])
        self.assertEqual(page["nodes"], [])

    def test_trial_evidence_survives_filtering_without_private_receipts(self):
        from arc_lab.controller import storage

        op = uuid.uuid4()
        self.db.execute(
            "INSERT INTO arc_work(operation,campaign,generation,spec,state) VALUES (%s,'demo',1,'{}','finished')",
            (op,),
        )
        key = storage.store(self.db, b'{"measured":true}')
        for kind in ("evaluation", "decision", "finding"):
            ref = self.graph.node(
                self.db,
                "demo",
                kind,
                kind,
                "",
                author="evaluator",
                operation=op,
                evidence=key,
            )
            if kind == "evaluation":
                evaluation = ref
        page = self.graph.view(self.db, "demo", q="finding", limit=1)
        self.assertEqual(
            page["nodes"][0]["trial_evidence"],
            [{"id": evaluation, "kind": "evaluation"}],
        )
        with self.assertRaises(ValueError):
            self.graph.public_artifact(self.db, "other", evaluation)
        with self.assertRaises(ValueError):
            self.graph.public_artifact(self.db, "demo", ref)

    def test_idempotent_operator_commands(self):
        request = str(uuid.uuid4())
        item = self.command("investigation", request=request)
        self.assertEqual(item, self.command("investigation", request=request))
        with self.assertRaises(ValueError):
            self.command("guidance", request=request)
        self.command("prioritize", node=item["id"], priority=50, revision=1)
        with self.assertRaisesRegex(ValueError, "direction changed"):
            self.command("pause", node=item["id"], revision=1)
        self.command("pause", node=item["id"], revision=2)
        self.assertIsNone(self.graph.select(self.db, "demo", uuid.uuid4()))
        self.command("resume", node=item["id"], revision=3)
        page = self.graph.view(self.db, "demo")
        self.assertEqual(page["frontier"][0]["revision"], 4)
        self.assertEqual(page["frontier"][0]["priority"], 50)
        self.assertEqual(page["frontier"][0]["status"], "queued")
        self.assertEqual(self.graph.view(self.db, "other")["nodes"], [])
        self.assertIsNone(self.leader.reserve())

    def test_distinguish_interpretation_repetition_and_replication(self):
        claim = dict(
            kind="finding",
            title="Result",
            body="It works",
            confidence="verified",
            status="passed",
        )
        k = self.graph.add(self.db, "demo", claim, "worker")
        self.assertEqual(
            self.graph.lookup(self.db, "demo", k)["confidence"], "interpretation"
        )
        with self.assertRaises(ValueError):
            self.graph.add(self.db, "demo", dict(claim, kind="evaluation"), "worker")
        with self.assertRaises(ValueError), self.db.transaction():
            self.graph.add(
                self.db,
                "other",
                dict(claim, links=[dict(target=k, relation="supports")]),
                "worker",
            )
        a = self.command("investigation")
        self.assertEqual(a, self.command("investigation", title=" INVESTIGATE  "))
        b = self.command("investigation", replicates=a["id"])
        self.assertNotEqual(a, b)

    def test_coalesced_wake_and_context_privacy(self):
        row = dict(name="demo", approved=5)
        self.assertTrue(self.graph.wake(self.db, row))
        self.assertFalse(self.graph.wake(self.db, row))
        for i in range(6):
            self.command("guidance", title=str(i))
        self.assertTrue(self.graph.wake(self.db, row))
        self.assertFalse(self.graph.wake(self.db, row))
        self.graph.node(
            self.db, "demo", "evaluation", "Measured", "WITHHELD", author="evaluator",
            metadata=dict(stale=True, private="WITHHELD"),
        )
        context = self.graph.context(self.db, "demo")
        self.assertTrue(context["nodes"][0]["metadata"]["stale"])
        self.assertNotIn("WITHHELD", json.dumps(context))


@unittest.skipUnless(
    importlib.util.find_spec("psycopg"), "requires controller dependencies"
)
class Lineages(unittest.TestCase):
    def test_combination_requires_same_base_and_consistent_edits(self):
        from arc_lab.controller.live import combine

        snapshot = dict(base="a" * 40, files={"lib/a": "original"})
        left = dict(base=snapshot["base"], changes={"lib/a": "better"})
        right = dict(base=snapshot["base"], changes={"lib/b": "new"})
        self.assertEqual(
            combine(snapshot, [left, right], ["lib/"]),
            {"lib/a": "better", "lib/b": "new"},
        )
        for invalid in (
            dict(right, base="b" * 40),
            dict(right, changes={"lib/a": "different"}),
            dict(right, changes={"protected": "x"}),
        ):
            with self.assertRaises(ValueError):
                combine(snapshot, [left, invalid], ["lib/"])
        self.assertEqual(snapshot["files"], {"lib/a": "original"})
