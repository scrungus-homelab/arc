import copy
import unittest
from importlib.util import find_spec
from unittest.mock import patch

from arc_lab.controller import resources

SETTINGS = dict(gpu_count=1, vram_mib=512, priority="low", deadline=120)


def fixture():
    return dict(
        metadata=dict(annotations={}),
        spec=dict(
            template=dict(
                metadata=dict(labels={}),
                spec=dict(
                    containers=[
                        dict(
                            name="evaluator",
                            args=["mounted-v1"],
                            resources=dict(requests={}, limits={}),
                        )
                    ],
                    volumes=[],
                ),
            )
        ),
    )


class Resources(unittest.TestCase):
    @patch("arc_lab.controller.resources.read_quota")
    def test_quota(self, read):
        limits = resources.reviewed({})
        for cpu, mem in (("3999m", "16Gi"), ("8", "8191Mi"), ("8", "unknown")):
            read.return_value = dict(
                hard={"pods": "2", "limits.cpu": cpu, "limits.memory": mem}
            )
            with self.assertRaises(ValueError):
                resources.check_quota(limits)
        read.return_value = dict(
            hard={
                "pods": "2",
                "count/jobs.batch": "50",
                "requests.nvidia.com/gpu": "2",
            },
            used={"requests.nvidia.com/gpu": "2"},
        )
        self.assertEqual(
            resources.check_quota(resources.reviewed(SETTINGS))["namespace"],
            "gpu-batch",
        )
        read.return_value["hard"]["requests.nvidia.com/gpu"] = "0"
        with self.assertRaises(ValueError):
            resources.check_quota(resources.reviewed(SETTINGS))

    def test_overrides(self):
        cap = dict(SETTINGS, cpu_milli=1000)
        self.assertEqual(resources.effective(cap, {"cpu_milli": 250})["cpu_milli"], 250)
        for change in (
            dict(cpu_milli=1001),
            dict(cpu_milli=True),
            dict(priority="normal"),
            dict(deadline=121),
            dict(gpu_count=0),
            dict(vram_mib=1),
            [],
        ):
            with self.assertRaises(ValueError):
                resources.effective(cap, change)

    def test_bounds(self):
        for update in (
            dict(vram_mib=10747),
            dict(deadline=301),
            dict(cpu_milli=0),
            dict(gpu_count=True),
            dict(priority="urgent"),
            dict(memory_mib=9000),
            dict(concurrency=2),
            dict(scratch_mib=0),
            dict(suspend=False),
        ):
            with self.subTest(update=update), self.assertRaises(ValueError):
                resources.reviewed({**SETTINGS, **update})

    @unittest.skipUnless(find_spec("psycopg"), "requires controller dependencies")
    def test_release(self):
        from arc_lab.controller.native import matches

        body = resources.configure(fixture(), SETTINGS)
        self.assertEqual(resources.phase(body), "queued")
        current = copy.deepcopy(body)
        current["spec"]["suspend"] = False
        self.assertEqual(resources.phase(current), "released")
        self.assertTrue(matches(current, resources.expected(body, current)))
        self.assertTrue(body["spec"]["suspend"])
        current["metadata"]["annotations"]["gpu.homelab/priority"] = "high"
        self.assertFalse(matches(current, resources.expected(body, current)))
        current["status"] = dict(active=1)
        self.assertEqual(resources.phase(current), "running")
        current["status"] = dict(terminating=1)
        self.assertEqual(resources.phase(current), "draining")
        self.assertEqual(resources.phase(None), "missing")

    def test_cpu(self):
        body = resources.configure(fixture(), dict(cpu_milli=500))
        self.assertNotIn("suspend", body["spec"])
        self.assertNotIn("runtimeClassName", body["spec"]["template"]["spec"])
