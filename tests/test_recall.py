"""Run with ARC_TEST_POSTGRES=1 against disposable PostgreSQL."""

import json
import os
import unittest
import uuid


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Recall(unittest.TestCase):
    def setUp(self):
        from arc_lab.controller import graph, recall, storage

        self.graph, self.recall, self.storage = graph, recall, storage
        db = self.db = storage.connect()
        self.addCleanup(db.close)
        db.autocommit = False  # close rolls back the entire isolated schema
        schema = "recall_" + uuid.uuid4().hex
        db.execute("CREATE SCHEMA " + schema)
        db.execute("SET LOCAL search_path TO " + schema)
        storage.migrate(db)
        for name in ("one", "two"):
            db.execute(
                """INSERT INTO arc_campaign
                (name,repository,package,mode,config,budget,spent)
                VALUES (%s,%s,'test','fixture','{}',100,0)""",
                (name, name),
            )
        self.op = uuid.uuid4()
        db.execute(
            """INSERT INTO arc_work(operation,campaign,generation,spec,state)
                    VALUES (%s,'one',1,'{}','finished')""",
            (self.op,),
        )

    def read(self, **kwargs):
        return self.recall.expand(self.db, "one", [dict(kind="recall", **kwargs)])[0]

    def test_scope_and_invalid_requests(self):
        hidden = self.graph.add(
            self.db, "two", dict(kind="finding", title="foreign"), "worker"
        )
        self.assertEqual(self.read(query="foreign"), {"matches": []})
        for key in (hidden, hidden + 1, True, 0, -1, 2**63, "1", None):
            self.assertEqual(self.read(node=key, artifact=True), {"error": "invalid"})
        for item in (
            {},
            dict(query="\0"),
            dict(query="x" * 501),
            dict(query="x", before=False),
            dict(query="x", artifact=True),
            dict(node=hidden, offset=-1),
        ):
            self.assertEqual(self.read(**item), {"error": "invalid"})
        self.assertEqual(
            self.recall.expand(self.db, "one", [None] * 50), [{"error": "invalid"}] * 8
        )
        with self.assertRaises(ValueError):
            self.recall.expand(self.db, "one", [], 1)

    def test_neighbour_and_search_paging(self):
        focus = self.graph.add(
            self.db, "one", dict(kind="question", title="why"), "worker"
        )
        ids = []
        for i in range(17):
            ids.append(
                self.graph.add(
                    self.db,
                    "one",
                    dict(
                        kind="finding",
                        title=f"sample {i}",
                        links=[dict(relation="contradicts", target=focus)],
                    ),
                    "worker",
                )
            )
        for options in (
            dict(query="sample"),
            dict(node=focus),
            dict(node=focus, query="sample"),
        ):
            page = self.read(**options)
            if "node" in options:
                self.assertIn(
                    dict(source=ids[-1], target=focus, relation="contradicts"),
                    page["edges"],
                )
            rest = self.read(**options, before=page["next_before"])
            self.assertEqual(
                [r["id"] for r in page["matches"] + rest["matches"]], ids[::-1]
            )
            self.assertNotIn("next_before", rest)

    def test_report_chunking_and_receipt(self):
        body = '🔥"\n' * 950
        key = self.graph.capture(
            self.db,
            dict(campaign="one", operation=self.op, spec={}),
            "worker",
            dict(
                state="failed",
                input_tokens=8,
                output_tokens=4,
                logs="private",
                value=dict(report=body, changes={"file": "private"}),
            ),
        )
        action = dict(kind="recall", node=key, artifact=True)
        combined = ""
        for _ in range(100):
            pages = self.recall.expand(self.db, "one", [action], 1024)
            self.assertLessEqual(len(json.dumps(pages).encode()), 1024)
            self.assertNotIn("private", json.dumps(pages))
            page = pages[0]
            self.assertEqual(page["artifact"]["input_tokens"], 8)
            self.assertEqual(page["node"]["status"], "failed")
            combined += page["node"]["body"]
            if "next_offset" not in page:
                break
            action["offset"] = page["next_offset"]
        self.assertEqual(combined, body)
        for budget in (2, 20, 21, 32, 128, 512, 4096):
            pages = self.recall.expand(self.db, "one", [action] * 9, budget)
            self.assertLessEqual(len(json.dumps(pages).encode()), budget)

    def test_consolidation_and_protected_evidence(self):
        db = self.db
        proposal = self.graph.add(
            db,
            "one",
            dict(kind="hypothesis", title="maybe", confidence="verified"),
            "worker",
        )

        def digest(after=0):
            return self.recall.consolidate(db, "one", after=after, interval=2)

        self.assertIsNone(digest())
        raw = dict(verdict="failed", evidence={"holdout": "private"})
        ref = self.storage.store(db, self.storage.encode(raw))
        ev = self.graph.node(
            db,
            "one",
            "evaluation",
            "Independent evaluation: failed",
            json.dumps(raw),
            author="evaluator",
            operation=self.op,
            status="failed",
            confidence="measured",
            evidence=ref,
        )
        self.graph.edge(db, "one", ev, proposal, "contradicts")
        self.assertEqual(self.read(query="private"), {"matches": []})
        page = self.read(node=ev, artifact=True)
        self.assertEqual(page["artifact"], dict(digest=ref, verdict="failed"))
        self.assertNotIn("private", json.dumps(page))
        first = digest()
        self.assertEqual(first["sources"][0]["confidence"], "speculation")
        self.assertEqual(first["sources"][1]["evidence"], ref)
        self.assertEqual(first["edges"][0]["relation"], "contradicts")
        self.assertNotIn("private", json.dumps(first))
        self.assertIsNone(digest(first["through"]))
        for _ in range(2):
            self.graph.add(db, "one", dict(kind="finding", title="later"), "worker")
        self.assertEqual(first, digest())
        self.assertGreater(digest(first["through"])["sources"][0]["id"], ev)
        self.assertEqual(self.graph.artifact(db, "one", ev), raw)

    def test_implementation_projection_and_combined_budget(self):
        record = {"changes": {"private.py": "private", "private.txt": None}}
        ref = self.storage.store(self.db, self.storage.encode(record))
        key = self.graph.node(
            self.db,
            "one",
            "implementation",
            "trial",
            "snapshot",
            author="worker",
            evidence=ref,
            metadata=record,
        )
        action = dict(kind="recall", node=key, artifact=True)
        pages = self.recall.expand(self.db, "one", [action] * 8, 1024)
        self.assertLessEqual(len(json.dumps(pages)), 1024)
        self.assertNotIn("private", json.dumps(pages))
        self.assertEqual(pages[0]["artifact"], dict(digest=ref, changed_files=2))
        self.assertNotIn("artifact", self.read(node=key))
