"""Synthetic checks for selecting a measurement without changing publication authority."""

import os
import unittest
import uuid
from unittest.mock import patch

import test_controller as base


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class GoalEvidence(unittest.TestCase):
    connection = base.Controller.connection
    change = base.Controller.change

    def setUp(self):
        from arc_lab.controller import storage, agenda, assessment, graph
        from psycopg.types.json import Jsonb

        base.Controller.setUp(self)
        self.change("create")
        self.db.execute("UPDATE arc_campaign SET mode='subscription' WHERE name='demo'")
        agenda.seed(self.db, "demo")
        self.policy = dict(
            package="a" * 40,
            evaluator="human",
            criteria={"metric": "lookup"},
            evolution=dict(family="lookup", measurements=5),
        )
        self.spec = dict(
            live=self.policy,
            snapshot=dict(base="b" * 40),
            revision=1,
            agenda=agenda.pin(self.db, "demo"),
        )
        self.op = uuid.uuid4()
        self.db.execute(
            """INSERT INTO arc_work(operation,campaign,generation,state,lane,reserved_tokens,spec)
                      VALUES (%s,'demo',1,'submitted','mastermind',1,%s)""",
            (self.op, Jsonb(self.spec)),
        )
        self.args = dict(
            campaign="demo", spec=self.spec, role="mastermind", operation=self.op
        )
        self.graph, self.match, self.agenda = graph, assessment, agenda
        recipe = dict(
            family="lookup", size=32, policy=storage.approval_digest(self.policy)
        )
        self.method = graph.node(
            self.db,
            "demo",
            "evaluator_version",
            "probe",
            "controlled",
            author="controller",
            metadata=recipe,
        )
        self.db.execute(
            "INSERT INTO arc_method(campaign,id,digest,tier) VALUES('demo',%s,%s,'validated')",
            (self.method, storage.digest(storage.encode(recipe))),
        )

    def test_primary_stays_authoritative_and_reuse_checks_the_grant(self):
        from arc_lab.controller import evolution
        from arc_lab.controller.mcp import registry

        catalog = self.match.catalog(self.db, "demo", self.policy)
        self.assertTrue(catalog["primary"])
        self.assertEqual(catalog["criteria"], {"metric": "lookup"})
        self.assertEqual(catalog["validated"][0]["id"], self.method)
        changed = dict(self.policy, evaluator="different")
        self.assertFalse(self.match.catalog(self.db, "demo", changed)["validated"])
        args = dict(
            implementation=1,
            method=self.method,
            hypothesis="sorted",
            falsifier="errors",
        )
        registry.check("worker", "measurements.propose", dict(args, request_id="a"))
        with self.assertRaises(ValueError):
            registry.check(
                "worker", "measurements.propose", dict(args, request_id="b", size=64)
            )
        turn = dict(
            self.args,
            attempt=uuid.uuid4(),
            investigation=1,
            spec=dict(self.spec, plan=dict(id=1)),
        )
        with patch.object(evolution, "retained", return_value=({}, {}, {})):
            _, pending = evolution.stage(self.db, turn, "measurements.propose", args)
            self.assertEqual(pending["args"]["size"], 32)
            self.db.execute("UPDATE arc_method SET tier='suspended'")
            with self.assertRaises(ValueError):
                evolution.stage(self.db, turn, "measurements.propose", args)

    def test_primary_match_rejects_unrelated_grades(self):
        from arc_lab.controller.storage import store

        key = self.graph.node(
            self.db,
            "demo",
            "evaluation",
            "Grade",
            "Verified",
            author="evaluator",
            operation=self.op,
            evidence=store(self.db, b"{}"),
            status="passed",
            metadata=dict(evaluator="human"),
        )
        item = dict(
            revision=1,
            outcome="achieved",
            evidence=[key],
            reason="Passed",
            disposition="needs_direction",
            question="Next?",
            options="More workloads",
        )
        with self.assertRaisesRegex(ValueError, "Explain"):
            self.agenda.review(self.db, "demo", self.op, item)
        item.update(
            assessment=dict(source="validated", criterion="probe", method=self.method)
        )
        with self.assertRaisesRegex(ValueError, "Unrelated"):
            self.agenda.review(self.db, "demo", self.op, item)
        item.update(assessment=dict(source="primary", criterion="lookup"))
        with self.db.transaction():
            self.agenda.review(self.db, "demo", self.op, item)
        goal = self.agenda.read(self.db, "demo")["goals"][0]
        self.assertEqual((goal["method"], goal["criterion"]), ("primary", "lookup"))

    def test_missing_measurement_preserves_goal(self):
        with self.db.transaction():
            self.agenda.review(
                self.db,
                "demo",
                self.op,
                dict(
                    revision=1,
                    outcome="retain",
                    disposition="needs_direction",
                    reason="No suitable metric",
                    question="Add timing?",
                    options="Draft a test",
                    missing_evaluator="Tail latency on fixed inputs",
                ),
            )
        result = self.agenda.read(self.db, "demo")
        self.assertEqual(result["focus"], 1)
        self.assertIn("Tail latency", result["waiting"]["missing_evaluator"])

    def test_experiment_rewording_and_revision(self):
        def add(title, question, inputs="holdout", **kw):
            item = dict(
                title=title,
                body=title,
                expected_output="experiment",
                kind="investigation",
                experiment=dict(
                    question=question, inputs=inputs, protocol="lookup", novelty=title
                ),
                **kw,
            )
            identity = self.match.experiment(self.db, self.args, item)
            return self.graph.add(
                self.db, "demo", item, "mastermind", self.op, experiment=identity
            )

        with self.assertRaisesRegex(ValueError, "Supply experiment"):
            self.match.experiment(
                self.db, self.args, dict(expected_output="experiment")
            )
        first = add("Benchmark", "Measure query latency")
        self.assertEqual(first, add("Rerun", "Test latency for queries"))
        self.assertNotEqual(first, add("Other", "Test latency for queries", "train"))
        self.assertNotEqual(
            first,
            add(
                "Repeat",
                "Measure query latency",
                replicates=first,
                reason="Independent sample",
            ),
        )
        self.spec["snapshot"]["base"] = "c" * 40
        self.assertNotEqual(first, add("Benchmark", "Measure query latency"))

    def test_director_pins_next_goal_to_approved_primary(self):
        key = self.graph.node(
            self.db, "demo", "finding", "Observed", "Verified", author="worker"
        )
        payload = dict(
            revision=1,
            outcome="achieved",
            disposition="continue",
            reason="Settled",
            evidence=[key],
            question="Can we improve lookup?",
            criterion="Fewer errors",
            decision="Keep candidate",
            novelty="New input",
            cost="one trial",
            next_method="primary",
        )
        with self.db.transaction():
            self.agenda.review(self.db, "demo", self.op, payload)
        state = self.agenda.read(self.db, "demo")
        self.assertEqual(state["goals"][0]["method"], "primary")
        with self.assertRaisesRegex(ValueError, "selected for this goal"):
            self.agenda.review(
                self.db,
                "demo",
                self.op,
                dict(payload, revision=2, next_method=self.method),
            )
