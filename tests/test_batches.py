import unittest
from unittest.mock import patch

from arc_lab.controller import batches
from arc_lab.controller import workspace as ws


class SeedBatches(unittest.TestCase):
    def test_policy(self):
        policy = dict(
            resources=dict(gpu_count=1), transport="mounted-v1", seed_batches=[[1], [2]]
        )
        batches.validate(policy)
        for parts in (
            [],
            [[1]],
            [[True], [2]],
            [[1], [1]],
            [[1], []],
            [[2**32], [1]],
            [[i] for i in range(17)],
        ):
            with self.assertRaises(ValueError):
                batches.validate(dict(policy, seed_batches=parts))
        for override in (
            dict(transport="inline"),
            dict(resources={}),
            dict(overlap_evaluation=True),
        ):
            with self.assertRaises(ValueError):
                batches.validate({**policy, **override})

    def test_forged_batch(self):
        parts = [[42], [7]]
        packet = batches.request(
            dict(operation="fixture", role="grade", files={}), parts, 0
        )
        record = dict(
            operation="fixture",
            role="grade",
            verdict="measured",
            binding=ws.digest(ws.encode(packet)),
            evidence=dict(
                seed_batch=packet["seed_batch"], measurements=[dict(seed=42, value=1)]
            ),
        )

        class DB:
            def execute(self, *args):
                return self

            def fetchall(self):
                return [dict(part=1, job_uid="a", manifest="input", result="result")]

        for change in (
            dict(
                evidence=dict(
                    seed_batch={"seeds": [7]}, measurements=[dict(seed=42, value=1)]
                )
            ),
            dict(
                evidence=dict(
                    seed_batch=packet["seed_batch"],
                    measurements=[dict(seed=7, value=1)],
                )
            ),
            dict(verdict="passed"),
            dict(binding="unbound"),
            dict(evidence={}),
        ):
            forged = dict(record, **change)
            with (
                patch.object(batches.handoff, "read", return_value=ws.encode(forged)),
                self.assertRaises(ValueError),
            ):
                batches.accept(DB(), packet, parts, forged)
