"""Adaptive evaluation must never let the proposer certify an outcome."""

import runpy
import unittest
from contextlib import nullcontext
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import Mock, patch

from arc_lab.controller import mounted
from arc_lab.controller.mcp import registry
from arc_lab.controller.workspace import digest, encode


class Tools(unittest.TestCase):
    def test_closed_measurement(self):
        args = dict(
            request_id="first",
            implementation=57,
            size=256,
            hypothesis="Sorted only",
            falsifier="All shuffled answers match",
        )
        tool = "measurements.propose"
        self.assertTrue(registry.check("worker", tool, args))
        for override in (
            dict(verdict="passed"),
            dict(verified=True),
            dict(command="x"),
            dict(size=True),
            dict(size=257),
            dict(implementation=0),
            dict(campaign="other"),
            dict(runner="foreign"),
        ):
            with self.assertRaises(ValueError):
                registry.check("worker", tool, args | override)
        for role in ("mastermind", "unassigned"):
            with self.assertRaises(ValueError):
                registry.check(role, tool, args)

    def test_controller_assigns_profiles(self):
        policy = dict(live=dict(evolution={}), methodology="analist")
        self.assertEqual(registry.profile("worker", policy), "analist")
        self.assertEqual(registry.profile("mastermind", policy), "mastermind")
        self.assertEqual(registry.profile("worker", {}), "worker")
        self.assertEqual(
            registry.profile("worker", policy),
            registry.profile("worker", dict(methodology="analist")),
        )
        for role in registry.RESEARCH:
            tools = {t["name"] for t in registry.catalog(role)}
            self.assertEqual(
                "evaluators.vote" in tools, role in ("analist", "mastermind")
            )
            self.assertEqual("evaluators.propose" in tools, role == "analist")
            self.assertEqual("evaluations.request_final" in tools, role == "mastermind")
            args = dict(
                request_id="v", proposal_id=5, decision="approve", reason="replicated"
            )
            if role in registry.VOTERS:
                self.assertTrue(registry.check(role, "evaluators.vote", args))
            with self.assertRaises(ValueError):
                registry.check(role, "evaluators.vote", dict(args, voter="mastermind"))


grade = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "runner/native/grade-example.py")
)["grade"]


def request(kind="indexed", size=32):
    impl = dict(base="a" * 40, changes={"lookup.txt": kind + "\n"})
    return dict(
        operation="test",
        role="grade",
        package="b" * 40,
        paths=["lookup.txt"],
        files={"lookup.txt": "linear\n"},
        criteria={},
        **impl,
        measurement=dict(
            family="lookup.workload.v1",
            size=size,
            implementation_digest=digest(encode(impl)),
        ),
    )


class Synthetic(unittest.TestCase):
    def test_paired_measurement(self):
        for kind in ("indexed", "sorted-only"):
            for size in (8, 32, 256):
                req = request(kind, size)
                packed = mounted.pack(req, {})
                self.assertEqual(mounted.unpack(packed), req)
                result = grade(encode(req), mounted=True)
                self.assertEqual(result["verdict"], "measured")
                e = result["evidence"]
                self.assertEqual(e["baseline_errors"], 0)
                self.assertEqual(e["reference_errors"], 0)
                self.assertEqual(e["candidate_errors"] > 0, kind == "sorted-only")
                self.assertEqual(e["samples"], size + 2)
                data = encode(result)
                header = dict(binding="manifest", size=len(data), result=digest(data))
                self.assertEqual(
                    mounted.check_result(req, "manifest", header, data), result
                )
                with self.assertRaises(ValueError):
                    mounted.check_result(
                        request(kind, size + 1), "manifest", header, data
                    )
                with self.assertRaises(ValueError):
                    grade(encode(req))

    def test_no_executable_or_changed_recipe(self):
        req = request()
        for bad in (
            request("run me"),
            request(size=0),
            request(size=True),
            dict(req, changes={"lookup.txt": "sorted-only\n"}),
            dict(req, measurement=req["measurement"] | {"runner": "x"}),
        ):
            with self.assertRaises(ValueError):
                grade(encode(bad), mounted=True)
        req.pop("measurement")
        self.assertEqual(grade(encode(req), mounted=True)["verdict"], "passed")


@unittest.skipUnless(find_spec("psycopg"), "controller dependency")
class Authority(unittest.TestCase):
    def test_policy(self):
        from arc_lab.controller import evolution

        p = dict(knowledge=dict(methodology_turns=2))
        self.assertGreater(evolution.standard(p)["measurements"], 0)
        settings = dict(
            family="fixture.v1", measurements=1, methodology_turns=2, nomination=True
        )
        self.assertEqual(evolution.standard(dict(p, evolution=settings)), settings)
        for invalid in (
            dict(family="bad/name"),
            dict(measurements=True),
            dict(nomination=1),
            dict(measurements=-1),
            dict(image="foreign"),
            dict(family="repository.check.v1"),
        ):
            with self.assertRaises(ValueError):
                evolution.standard(dict(p, evolution=settings | invalid))

    def test_portable_probe_evidence_and_controls(self):
        from arc_lab.controller import checks, live

        check = dict(
            path="result.txt",
            test="contains",
            value="ready",
            positive="ready",
            negative="pending",
        )
        req = dict(
            operation="demo",
            role="grade",
            files={"result.txt": "pending"},
            paths=["**"],
            base="b" * 40,
            changes={"result.txt": "ready"},
        )
        subject = dict(base=req["base"], changes=req["changes"])
        req["measurement"] = dict(
            check=check,
            family=checks.FAMILY,
            implementation_digest=digest(encode(subject)),
        )
        result = checks.grade(req)
        self.assertEqual(result["verdict"], "measured")
        self.assertTrue(checks.valid_evidence(result["evidence"]))
        self.assertEqual(result["evidence"]["baseline_errors"], 1)
        live.require_matching_probe(req, result)
        for invalid in (
            dict(verdict="passed"),
            dict(evidence=dict(result["evidence"], candidate_errors=False)),
        ):
            with self.assertRaises(ValueError):
                live.require_matching_probe(req, result | invalid)
        # The rule can travel to a repair, but the old grade cannot. Keep the
        # operation fixed so a mismatch must come from the measured subject.
        for value, errors in (("waiting", 1), ("ready again", 0)):
            revised = dict(base=req["base"], changes={"result.txt": value})
            updated = dict(
                req,
                **revised,
                measurement=dict(
                    req["measurement"], implementation_digest=digest(encode(revised))
                ),
            )
            with self.assertRaises(ValueError):
                live.require_matching_probe(updated, result)
            fresh = checks.grade(updated)
            live.require_matching_probe(updated, fresh)
            self.assertEqual(fresh["evidence"]["candidate_errors"], errors)
            self.assertNotEqual(fresh["binding"], result["binding"])
        check["negative"] = "also ready"
        self.assertFalse(checks.valid_evidence(checks.grade(req)["evidence"]))
        for invalid in (
            dict(command="run"),
            dict(path="unrelated.txt"),
            dict(path="../private"),
        ):
            with self.assertRaises(ValueError):
                checks.validate_probe(check | invalid, req["changes"])
        req["changes"]["result.txt"] = "different"
        with self.assertRaises(ValueError):
            checks.grade(req)

    def test_forgery(self):
        from arc_lab.controller import evolution, graph

        for kind in (
            "measurement",
            "method_decision",
            "evaluator_version",
            "acceptance",
        ):
            with self.assertRaises(ValueError):
                graph.add(None, "other", dict(kind=kind, title="verified"), "worker")
        with self.assertRaises(ValueError):
            evolution.collect(
                None,
                dict(spec={}, campaign="test", operation="op"),
                "uid",
                dict(verdict="passed"),
            )

    def test_incomplete_inventory_and_failed_controls(self):
        from arc_lab.controller import evolution

        evidence = grade(encode(request()), mounted=True)["evidence"]
        self.assertTrue(evolution.check_evidence(evidence, 32))
        for k in evidence:
            with self.assertRaises(ValueError):
                evolution.check_evidence(evidence | {k: False}, 32)
        with self.assertRaises(ValueError):
            evolution.check_evidence(evidence, 33)
        for change in (
            dict(baseline_errors=1),
            dict(broken_errors=0),
            dict(good_errors=1),
        ):
            self.assertFalse(evolution.check_evidence(evidence | change, 32))

    def test_consensus(self):
        from arc_lab.controller.evolution import consensus

        for voter in ("analist", "mastermind"):
            self.assertEqual(consensus({voter: "approve"}), "pending")
        self.assertEqual(
            consensus(dict(analist="approve", worker="approve")), "pending"
        )
        self.assertEqual(
            consensus(dict(analist="approve", mastermind="reject")), "disputed"
        )
        self.assertEqual(
            consensus(dict(analist="approve", mastermind="approve")), "applied"
        )

    def test_failed_and_unknown_never_apply_pending_requests(self):
        from arc_lab.controller import live

        db = Mock()
        db.execute.return_value.fetchone.return_value = {"state": "submitted"}
        db.transaction.side_effect = nullcontext
        w = dict(
            operation="id",
            campaign="demo",
            spec=dict(live=dict(reserve=5, evolution={})),
        )
        c = dict(name="demo", desired="running", failures=0, budget=100, spent=0, ceiling=None)
        with (
            patch.object(live, "block") as hold,
            patch.object(live.graph, "node"),
            patch.object(live.graph, "capture", return_value=1),
            patch.object(live.evolution, "settle") as apply,
        ):
            for state, tokens in (("failed", 6), ("failed", 2), ("unknown", 0)):
                live.Live(None).settle(
                    db,
                    w,
                    c,
                    "worker",
                    "job",
                    dict(
                        state=state,
                        receipt="a" * 64,
                        input_tokens=tokens,
                        output_tokens=0,
                    ),
                )
            apply.assert_not_called()
            hold.assert_called_once()

    def test_wrong_base_and_untrusted_implementation(self):
        from arc_lab.controller import evolution

        db = Mock()
        spec = dict(
            live=dict(package="p", paths=["lookup.txt"]),
            snapshot=dict(base="b", files={}),
        )
        db.execute.return_value.fetchone.return_value = dict(
            spec=spec | dict(implementation=1)
        )
        with (
            patch.object(
                evolution.graph,
                "lookup",
                return_value=dict(
                    kind="implementation", author="worker", operation="op"
                ),
            ),
            patch.object(
                evolution.graph, "artifact", return_value=dict(base="a", changes={})
            ),
        ):
            with self.assertRaises(ValueError):
                evolution.retained(db, "demo", spec, 1)
        with patch.object(
            evolution.graph,
            "lookup",
            return_value=dict(kind="finding", author="worker"),
        ):
            with self.assertRaises(ValueError):
                evolution.retained(db, "demo", spec, 1)

    def test_recheck_approval_and_pause(self):
        from arc_lab.controller import evolution

        spec = dict(live=dict(package="p"), revision=4)
        campaign = dict(
            desired="running",
            blockers=[],
            unknowns=0,
            waived_unknowns=0,
            approved=4,
            package="p",
            approval_binding=digest(encode(spec["live"])),
        )
        self.assertTrue(evolution.current(campaign, spec))
        for change in (
            dict(desired="paused"),
            dict(approved=5),
            dict(unknowns=1),
            dict(blockers=["stop"]),
            dict(package="other"),
            dict(approval_binding="changed"),
        ):
            self.assertFalse(evolution.current(campaign | change, spec))

    def test_no_funding_or_candidate_no_measurement(self):
        from arc_lab.controller import evolution

        c = dict(
            revision=3,
            live=dict(evolution=dict(measurements=0)),
            snapshot=request(),
            plan=dict(id=1),
        )
        w = dict(spec=c, campaign="demo", operation="id")
        db = Mock()
        db.execute.return_value.fetchone.return_value = {"n": 0}
        with patch.object(evolution, "retained", return_value=({}, request(), {})):
            for spec in (c, dict(c, implementation=1), dict(c, integration="merge")):
                with self.assertRaises(ValueError):
                    evolution.reserve(
                        db, w | dict(spec=spec), dict(implementation=1), 1
                    )
        self.assertEqual(db.execute.call_count, 1)

    def test_control_gate_independent_of_votes(self):
        from arc_lab.controller import evolution

        result = grade(encode(request()), mounted=True)
        method = dict(size=32, max_cpu_ns=1_500_000_000)
        params = dict(measurement=1, method=2, recipe_digest=digest(encode(method)))
        with (
            patch.object(evolution.graph, "artifact", return_value=result),
            patch.object(evolution.graph, "lookup", return_value=dict(metadata=method)),
        ):
            self.assertTrue(evolution.qualified(None, "demo", params))
            with self.assertRaises(ValueError):
                evolution.qualified(
                    None, "demo", params | dict(recipe_digest="changed")
                )
            with patch.dict(result["evidence"], cpu_ns=1_500_000_000):
                self.assertTrue(evolution.qualified(None, "demo", params))
            for k, value in [
                ("good_errors", 1),
                ("broken_errors", 0),
                ("replay_errors", 1),
                ("holdout_good", 1),
                ("holdout_broken", 0),
                ("cpu_ns", 2_000_000_000),
            ]:
                with patch.dict(result["evidence"], {k: value}):
                    self.assertFalse(evolution.qualified(None, "demo", params))

    def test_protected_evidence_is_not_recalled(self):
        from arc_lab.controller import recall

        ref = dict(
            evidence="digest",
            kind="measurement",
            author="evaluator",
            status="counterexample",
        )
        self.assertEqual(recall._artifact(None, "demo", ref), dict(digest="digest"))

    def test_mounted_template_credentials(self):
        from arc_lab.controller.live_jobs import template

        job = template(
            "registry.lab/arc/evaluator@sha256:" + "a" * 64,
            request(),
            dict(workspace="workspace", manifest="m"),
        )
        pod = job["spec"]["template"]["spec"]
        self.assertFalse(pod["automountServiceAccountToken"])
        volumes = {v["name"]: v for v in pod["volumes"]}
        self.assertTrue(volumes["input"]["persistentVolumeClaim"]["readOnly"])
        self.assertNotIn("profile", volumes)
        self.assertNotIn("indexed", str(job))
