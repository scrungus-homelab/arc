"""Offline research rehearsal with real CPU workloads, PostgreSQL and local Git."""

import json
import os
import unittest

import test_live_controller as live
from runner.exploration.benchmark import BASE, TRIAL, REFINED, run
from runner.exploration.campaign import OfflineJobs, direct, grade, investigate


class Benchmark(unittest.TestCase):
    def test_planning_from_measurements(self):
        # Exercise the actual scripts even on hosts without PostgreSQL.
        nodes = []
        packet = dict(context=dict(nodes=nodes), snapshot=dict(files=BASE))

        def record(actions):
            for action in actions:
                nodes.append(dict(action, id=len(nodes) + 1))

        record(direct(packet)["actions"])
        profile, trial = sorted(
            (node for node in nodes if node["kind"] == "investigation"),
            key=lambda n: n["priority"],
        )
        loss = investigate(dict(packet, plan=trial))
        record(loss["actions"])
        record([dict(kind="implementation", title="Rejected candidate")])
        self.assertEqual(direct(packet)["actions"][0]["kind"], "summary")
        inspection = investigate(dict(packet, plan=profile))
        self.assertFalse(inspection["changes"])
        record(inspection["actions"])
        (follow_up,) = direct(packet)["actions"]
        self.assertEqual(follow_up["lineage"], nodes[-2]["id"])
        child = investigate(
            dict(packet, plan=follow_up, snapshot=dict(files=loss["changes"]))
        )
        self.assertEqual(loss["changes"] | child["changes"], REFINED)
        # Counterfactual feedback should change the next proposed experiment.
        counterfactual = dict(
            loss["actions"][0], id=1, body=json.dumps(dict(candidate=1, baseline=2))
        )
        alternative = direct(dict(context=dict(nodes=[counterfactual])))
        self.assertEqual(
            alternative["actions"][0]["title"], "Replicate on larger inputs"
        )

    def test_comparison_budget(self):
        trial, refined = [
            grade(dict(files=BASE, changes=files)) for files in (TRIAL, REFINED)
        ]
        self.assertEqual(trial["verdict"], "failed")
        self.assertEqual(refined["verdict"], "passed")
        for review in (trial, refined):
            self.assertTrue(review["evidence"]["correct"])
            self.assertGreater(review["evidence"]["cpu_ns"], 0)
            self.assertEqual(review["evidence"]["queries"], 30)
        self.assertGreater(
            trial["evidence"]["candidate"], trial["evidence"]["incumbent"]
        )
        self.assertLess(
            refined["evidence"]["candidate"], trial["evidence"]["incumbent"]
        )
        with self.assertRaises(ValueError):
            run({"../search.py": "pass"}, 1)


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Exploration(unittest.TestCase):
    connection = live.Research.connection
    change = live.Research.change

    def setUp(self):
        live.Research.setUp(self)
        self.jobs.live.agent = self.jobs.live.evaluator = self.runtime = OfflineJobs(lambda: self.db)
        self.p.update(
            paths=list(TRIAL),
            turns=3,
            budget=24,
            objective="Reduce comparisons on sorted key lookups.",
        )
        os.environ["ARC_CAMPAIGNS"] = json.dumps({"demo": self.p})
        self.change("pause", revision=2)
        self.change(
            "configure",
            revision=3,
            turns=3,
            model="demo",
            objective=self.p["objective"],
        )
        self.change("budget", revision=4, budget=self.p["budget"])
        self.change("approve", revision=5)

    def tick_until(self, predicate):
        for _ in range(60):
            self.leader.tick()
            if predicate():
                return
            self.assertFalse(self.control.campaigns(self.db)[0]["blockers"])
        self.fail("campaign did not reach the expected state within 60 ticks")

    def test_recall_beyond_recent_window(self):
        from arc_lab.controller import graph

        with self.db.transaction():
            earlier = graph.add(
                self.db,
                "demo",
                dict(
                    kind="finding",
                    title="Prior profile",
                    body="Repeated keys observed.",
                ),
                "worker",
            )
            for i in range(30):
                graph.add(
                    self.db,
                    "demo",
                    dict(kind="question", title=f"Unrelated question {i}"),
                    "mastermind",
                )
            focus = graph.add(
                self.db,
                "demo",
                dict(
                    kind="investigation",
                    title="Review prior profile",
                    links=[dict(target=earlier, relation="motivated_by")],
                ),
                "mastermind",
            )
        self.assertNotIn(
            earlier, [n["id"] for n in graph.context(self.db, "demo")["nodes"]]
        )
        focused = graph.context(self.db, "demo", focus=focus)
        recalled = next(n for n in focused["nodes"] if n["id"] == earlier)
        self.assertEqual(recalled["body"], "Repeated keys observed.")
        self.assertEqual(recalled["confidence"], "interpretation")

    def test_explore(self):
        self.tick_until(lambda: self.runtime.pending)
        first = self.db.execute("SELECT operation,job_uid FROM arc_review").fetchone()
        self.assertTrue(first["job_uid"])
        self.assertEqual(self.git("rev-parse", "arc/research"), self.tip)
        self.db.close()
        self.db = self.connection()
        self.leader = self.control.Coordinator(self.db, "replacement", self.jobs)
        self.tick_until(
            lambda: self.control.campaigns(self.db)[0]["desired"] == "paused"
        )
        self.leader.reconcile(first["operation"])
        self.leader.tick()

        campaign = self.control.campaigns(self.db)[0]
        self.assertFalse(campaign["blockers"])
        self.assertEqual(campaign["unknowns"], 0)
        self.check_settlement(campaign)
        self.check_publication(first)
        self.check_dashboard(campaign)

    def check_settlement(self, campaign):
        usage = self.db.execute(
            "SELECT role,tokens,receipt FROM arc_usage WHERE campaign='demo'"
        ).fetchall()
        # Six tokens remain after grading. One final review fits, a new pair does not.
        self.assertCountEqual(
            [u["role"] for u in usage], ["mastermind", "worker"] * 3 + ["mastermind"]
        )
        for row in usage:
            receipt = row["receipt"]
            self.assertTrue(receipt["synthetic"])
            self.assertEqual(
                receipt["input_tokens"] + receipt["output_tokens"], row["tokens"]
            )
        self.assertEqual(sum(u["tokens"] for u in usage), campaign["spent"])
        self.assertEqual(campaign["spent"], 21)
        self.assertEqual(len(self.runtime.dispatched), 9)

    def check_publication(self, first):
        rows = self.db.execute("""
            SELECT w.state, a.data, t.receipt, r.result, r.job_uid
            FROM arc_work w JOIN arc_artifact a ON a.digest=w.evidence
            JOIN arc_turn t ON t.operation=w.operation AND t.role='worker'
            LEFT JOIN arc_review r ON r.operation=w.operation
            WHERE w.campaign='demo' ORDER BY w.created
        """).fetchall()
        self.assertEqual([r["state"] for r in rows], ["finished"] * 3)
        failed, profile, passed = rows
        self.assertEqual(failed["job_uid"], first["job_uid"])
        self.assertEqual(failed["result"]["verdict"], "failed")
        for row in (failed, passed):
            evidence = row["result"]["evidence"]
            self.assertGreater(evidence["cpu_ns"], 0)
            self.assertTrue(evidence["correct"])
        self.assertIsNone(profile["result"])
        self.assertEqual(passed["result"]["verdict"], "passed")
        self.assertEqual(
            [r["receipt"]["value"]["changes"] for r in rows],
            [TRIAL, {}, {"search.py": REFINED["search.py"]}],
        )
        head = self.git("rev-parse", "arc/research")
        self.assertEqual(
            [json.loads(bytes(r["data"]))["head"] for r in rows],
            [self.tip, self.tip, head],
        )
        self.assertEqual(self.git("rev-parse", "arc/research^"), self.tip)
        self.assertEqual(self.git("rev-parse", "main"), self.tip)
        for path, content in REFINED.items():
            self.assertEqual(self.git("show", "arc/research:" + path), content.strip())

    def check_dashboard(self, campaign):
        from arc_lab.controller import graph

        dashboard = graph.view(self.db, "demo")
        self.assertEqual(dashboard["objective"], self.p["objective"])
        self.assertEqual(dashboard["usage"]["tokens"], campaign["spent"])
        self.assertCountEqual(
            [i["title"] for i in dashboard["frontier"]],
            ["Inspect ordering", "Sort then search", "Direct bisection"],
        )
        nodes = dashboard["nodes"]
        hypotheses = [n for n in nodes if n["kind"] == "hypothesis"]
        self.assertEqual([n["confidence"] for n in hypotheses], ["speculation"] * 2)
        findings = [n for n in nodes if n["kind"] == "finding"]
        self.assertEqual([n["confidence"] for n in findings], ["interpretation"] * 3)
        evaluations = [n for n in nodes if n["kind"] == "evaluation"]
        self.assertEqual(len(evaluations), 2)
        for node in evaluations:
            self.assertEqual(node["author"], "evaluator")
            artifact = graph.artifact(self.db, "demo", node["id"])
            self.assertEqual(artifact["evidence"], json.loads(node["body"]))
            self.assertEqual(
                node["confidence"],
                "verified" if artifact["verdict"] == "passed" else "measured",
            )
        self.assertCountEqual(
            [n["body"] for n in nodes if n["kind"] == "acceptance"],
            [self.git("rev-parse", "arc/research")],
        )

        results = graph.view(self.db, "demo", q="Preprocessing cost")
        loss = next(n for n in results["nodes"] if n["title"] == "Preprocessing cost")
        self.assertGreater(
            json.loads(loss["body"])["candidate"], json.loads(loss["body"])["baseline"]
        )
        titles = {n["id"]: n["title"] for n in nodes}
        links = [
            (titles[e["source"]], e["relation"], titles[e["target"]])
            for e in dashboard["edges"]
        ]
        self.assertIn(("Preprocessing cost", "contradicts", "Preprocess"), links)
        self.assertCountEqual(
            [
                target
                for source, relation, target in links
                if source == "Direct bisection" and relation == "combines"
            ],
            ["Input profile", "Preprocessing cost"],
        )
        implementations = {n["id"] for n in nodes if n["kind"] == "implementation"}
        self.assertEqual(len(implementations), 2)
        self.assertTrue(
            any(
                e["relation"] == "continues"
                and e["target"] in implementations
                and titles[e["source"]] == "Direct bisection"
                for e in dashboard["edges"]
            )
        )

    def test_director_can_continue_while_evaluation_pending(self):
        from unittest.mock import patch
        from arc_lab.controller import session
        import base64

        self.p["overlap_evaluation"] = True
        os.environ["ARC_CAMPAIGNS"] = json.dumps({"demo": self.p})
        self.change("pause", revision=6)
        self.change("approve", revision=7)
        observe = self.runtime.observe

        def hold(body, uid):
            spec = session.unpack(
                base64.b64decode(
                    body["spec"]["template"]["spec"]["containers"][0]["args"][0]
                )
            )
            if spec["role"] == "grade":
                return "submitted", uid, None
            return observe(body, uid)

        with patch.object(self.runtime, "observe", hold):
            self.tick_until(
                lambda: self.db.execute(
                    "SELECT count(*) AS n FROM arc_turn WHERE role='mastermind' AND state='finished'"
                ).fetchone()["n"]
                == 2
            )
            self.assertEqual(
                self.db.execute(
                    "SELECT count(*) AS n FROM arc_work WHERE evaluating AND state='submitted'"
                ).fetchone()["n"],
                1,
            )
            self.assertEqual(
                self.db.execute("SELECT count(*) AS n FROM arc_work").fetchone()["n"], 2
            )
        self.tick_until(
            lambda: self.control.campaigns(self.db)[0]["desired"] == "paused"
        )
        self.assertEqual(self.control.campaigns(self.db)[0]["spent"], 21)
