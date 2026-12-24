"""Boundaries for campaign-local claims and untrusted projections."""

import json
import os
from pathlib import Path
import tempfile
import unittest
import uuid
from unittest.mock import patch

import test_controller as base
from arc_lab.controller.mcp import registry


class Permissions(unittest.TestCase):
    def test_roles_and_closed_arguments(self):
        for adaptive in (False, True):
            live = dict(knowledge={})
            if adaptive:
                live["evolution"] = {}
            for role, task in [
                ("mastermind", None),
                ("worker", None),
                ("worker", "analist"),
                ("worker", "replication"),
            ]:
                profile = registry.profile(role, dict(live=live, methodology=task))
                names = {t["name"] for t in registry.catalog(profile)}
                self.assertIn("knowledge.challenge", names)
                self.assertIn("observations.inspect", names)
                self.assertEqual("knowledge.review" in names, task == "analist")
                self.assertEqual(
                    "methodology.commission" in names,
                    task == "analist" or role == "mastermind",
                )
                self.assertEqual(
                    "evaluators.vote" in names,
                    adaptive and (task == "analist" or role == "mastermind"),
                )
                self.assertEqual("campaign.conclude" in names, role == "mastermind")
        for role in registry.BOTH + registry.RESEARCH:
            self.assertFalse(
                any(t["name"].startswith("knowledge.") for t in registry.catalog(role))
            )
        args = dict(id=5, expected_revision=1, request_id="c", reason="Contradiction")
        for extra in (
            dict(campaign="other"),
            dict(status="validated"),
            dict(id=True),
            dict(author="analist"),
        ):
            with self.assertRaises(ValueError):
                registry.check("k_worker", "knowledge.challenge", args | extra)


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Claims(unittest.TestCase):
    connection = base.Controller.connection
    change = base.Controller.change

    def setUp(self):
        from arc_lab.controller import graph, knowledge, knowledge_notes

        base.Controller.setUp(self)
        self.k, self.g, self.notes = knowledge, graph, knowledge_notes
        self.change("create")
        self.change("create", name="other")
        package = self.db.execute(
            "SELECT package FROM arc_campaign WHERE name='demo'"
        ).fetchone()["package"]
        self.live = dict(
            transport="mounted-v1",
            turns=3,
            repository="owner/demo",
            base="a" * 40,
            package=package,
            paths=["sort.py"],
            objective="ordering",
            knowledge=dict(methodology_turns=2, sources={"spec": "v2"}),
        )
        self.k.validate(self.live)
        self.enterContext(
            patch.dict(
                os.environ,
                ARC_CAMPAIGNS=json.dumps({"demo": self.live, "other": self.live}),
            )
        )
        self.args = dict(
            subject="Ordering",
            claim="Input must be sorted",
            conditions="Contract 2",
            reason="Reviewed input contract",
            type="constraint",
            source="spec",
            evidence_ids=[],
        )

    def command(self, args, tool="knowledge.propose_update", request=None):
        return self.g.command(
            self.db,
            dict(
                campaign="demo",
                action=tool,
                body=args["reason"],
                request=request or str(uuid.uuid4()),
                args=args,
            ),
            "test",
        )["id"]

    def review(self, key, revision, decision="validate"):
        with self.db.transaction():
            return self.k.apply(
                self.db,
                "demo",
                "knowledge.review",
                dict(
                    id=key,
                    expected_revision=revision,
                    decision=decision,
                    reason="Reviewed",
                    evidence_ids=[],
                ),
                self.live,
                self.live["base"],
                "analist",
            )

    def read(self, key, **args):
        return self.k.dashboard(
            self.db, dict(campaign="demo", tool="knowledge.read", id=key, **args)
        )["record"]

    def test_operator_and_dependencies(self):
        req = str(uuid.uuid4())
        key = self.command(self.args, request=req)
        self.assertEqual(key, self.command(self.args, request=req))
        with self.assertRaises(ValueError):
            self.command(self.args | dict(claim="Different"), request=req)
        self.assertEqual(self.read(key)["group"], "leads")
        self.review(key, 1)
        dep = self.command(self.args | dict(subject="Presorted", dependencies=[key]))
        self.review(dep, 1)
        self.assertEqual(self.read(dep)["group"], "current")
        self.assertEqual(
            self.k.dashboard(
                self.db, dict(campaign="demo", tool="knowledge.search", related=key)
            )["items"][0]["id"],
            dep,
        )
        self.command(
            self.args | dict(target_id=key, expected_revision=2, claim="New contract")
        )
        self.assertEqual(self.read(key)["claim"], self.args["claim"])
        self.assertEqual(self.read(key)["pending"]["claim"], "New contract")
        with self.assertRaises(ValueError):
            self.review(key, 2)
        self.review(key, 3)
        self.assertEqual(self.read(key, revision=2)["group"], "history")
        self.assertEqual(self.read(dep)["status"], "stale")
        self.review(key, 4, "withdraw")
        self.assertEqual(self.read(key)["group"], "history")

    def test_scope_and_challenge(self):
        key = self.command(self.args)
        self.review(key, 1)
        self.command(
            dict(id=key, expected_revision=2, reason="Check coverage"),
            "knowledge.challenge",
        )
        item = self.read(key)
        self.assertEqual(item["group"], "current")
        self.assertTrue(item["review"])
        self.review(key, 3, "dispute")
        self.assertEqual(self.read(key)["group"], "warnings")
        with self.assertRaises(ValueError):
            self.k.dashboard(
                self.db, dict(campaign="other", tool="knowledge.read", id=key)
            )
        with self.assertRaises(ValueError):
            self.command(
                self.args
                | dict(
                    dependencies=[
                        self.g.node(
                            self.db, "other", "hypothesis", "test", "", author="worker"
                        )
                    ]
                )
            )
        self.assertEqual(
            self.k.dashboard(self.db, dict(campaign="other", tool="knowledge.search"))[
                "items"
            ],
            [],
        )

    def test_minimums_and_plan(self):
        key = self.command(self.args | dict(type="finding"))
        with self.assertRaises(ValueError):
            self.review(key, 1)
        self.k.apply(
            self.db,
            "demo",
            "knowledge.plan_validation",
            dict(
                id=key,
                expected_revision=1,
                variation="datasets",
                executions=3,
                datasets=2,
                reason="Require diversity",
            ),
            self.live,
            self.live["base"],
            "analist",
        )
        item = self.read(key)
        self.assertIn("datasets 0/2", item["unmet"])
        self.assertIn("executions 0/3", item["unmet"])
        runs = [dict(datasets=x, controls=["ordered"]) for x in (1, 2, 2)]
        self.assertEqual(self.k.requirements({}, item["plan"], runs), [])
        self.assertIn(
            "executions 3/5",
            self.k.requirements(dict(executions=5), item["plan"], runs),
        )
        with self.assertRaises(ValueError):
            self.k.validate(
                self.live
                | dict(
                    knowledge={"methodology_turns": 1, "rules": {"executions": True}}
                )
            )

    def test_precommit_and_counterevidence(self):
        from psycopg.types.json import Jsonb
        from arc_lab.controller.storage import encode, store

        self.live["evaluator"] = "synthetic"
        self.enterContext(
            patch.dict(os.environ, ARC_CAMPAIGNS=json.dumps({"demo": self.live}))
        )
        impl = self.g.node(
            self.db, "demo", "implementation", "Candidate", "", author="worker"
        )

        def grade(verdict):
            op = uuid.uuid4()
            spec = dict(live=self.live, snapshot=dict(base=self.live["base"]))
            self.db.execute(
                """INSERT INTO arc_work(operation,campaign,generation,spec,state)
                VALUES (%s,'demo',1,%s,'finished')""",
                (op, Jsonb(spec)),
            )
            result = dict(
                verdict=verdict,
                evidence={"protected": "private marker"},
                operation=str(op),
            )
            self.db.execute(
                """INSERT INTO arc_review(operation,request,job_uid,result)
                VALUES (%s,'{}',%s,%s)""",
                (op, str(uuid.uuid4()), Jsonb(result)),
            )
            key = self.g.node(
                self.db,
                "demo",
                "evaluation",
                "Evaluation",
                "",
                author="evaluator",
                operation=op,
                evidence=store(self.db, encode(result)),
                status=verdict,
            )
            self.g.edge(self.db, "demo", key, impl, "tests")
            self.k.observe(
                self.db,
                dict(spec=spec, campaign="demo", operation=op),
                key,
                [("evaluation", verdict)],
            )
            return key

        first = grade("passed")
        key = self.command(self.args | dict(type="finding", evidence_ids=[first]))
        self.k.apply(
            self.db,
            "demo",
            "knowledge.plan_validation",
            dict(
                id=key,
                expected_revision=1,
                variation="repeatability",
                executions=2,
                reason="Repeat",
            ),
            self.live,
            self.live["base"],
            "analist",
        )
        second = grade("passed")

        def validate(ids):
            return self.k.apply(
                self.db,
                "demo",
                "knowledge.review",
                dict(
                    id=key,
                    expected_revision=2,
                    decision="validate",
                    reason="Repeated",
                    evidence_ids=ids,
                ),
                self.live,
                self.live["base"],
                "analist",
            )

        with self.assertRaises(ValueError):
            validate([first, second, second])
        third = grade("passed")
        validate([second, third])
        self.assertEqual(self.read(key)["group"], "current")
        self.assertFalse(self.read(key)["review"])
        contrary = grade("failed")
        row = self.read(key)
        self.assertEqual(row["challenge"]["evidence_ids"], [contrary])
        self.assertNotIn("private marker", str(row))
        self.assertIn(
            key,
            [
                r["id"]
                for r in self.k.dashboard(
                    self.db,
                    dict(campaign="demo", tool="knowledge.search", queue="review"),
                )["items"]
            ],
        )

    def test_markdown_roundtrip(self):
        key = self.command(self.args)
        self.review(key, 1)
        with tempfile.TemporaryDirectory() as root:
            memory = self.notes.MemoryNotes()
            disk = self.notes.MarkdownNotes(root)
            for adapter in (memory, disk):
                page = self.notes.project(self.db, "demo", adapter)
                self.assertEqual(page[0]["status"], "snapshot")
                self.assertEqual(self.notes.project(self.db, "demo", adapter), page)
                with self.assertRaises(ValueError):
                    self.notes.project(self.db, "other", adapter)
            path = Path(root, page[0]["note"])
            self.assertEqual(path.read_text(), memory.notes[path.name])
            path.write_text(
                path.read_text().replace("must be sorted", "may be shuffled")
            )
            self.assertEqual(
                self.notes.project(self.db, "demo", disk)[0]["status"], "conflict"
            )
            self.assertEqual(
                self.notes.project(self.db, "demo", disk, True)[0]["status"], "proposed"
            )
            self.assertIn("may be shuffled", self.read(key)["pending"]["claim"])
            self.assertEqual(self.read(key)["claim"], self.args["claim"])
            self.assertIn("may be shuffled", path.read_text())
            path.unlink()
            path.symlink_to(Path(root, ".arc-campaign"))
            with self.assertRaises(OSError):
                disk.create(path.name, "ignored")

    def test_briefing_budget_and_search(self):
        key = self.command(self.args)
        self.review(key, 1)
        self.review(key, 2, "dispute")
        for i in range(18):
            self.command(self.args | dict(subject="Other " + str(i)))
        brief = self.k.context(
            self.db, "demo", dict(live=self.live, snapshot=dict(base=self.live["base"]))
        )
        self.assertEqual(brief["knowledge"][0]["id"], key)
        self.assertLessEqual(len(json.dumps(brief["knowledge"]).encode()), 2048)
        page = self.k.dashboard(
            self.db, dict(campaign="demo", tool="knowledge.search", query="Other")
        )
        self.assertEqual(len(page["items"]), 12)
        self.assertEqual(
            len(
                self.k.dashboard(
                    self.db,
                    dict(
                        campaign="demo",
                        tool="knowledge.search",
                        query="Other",
                        before=page["next_before"],
                    ),
                )["items"]
            ),
            6,
        )
