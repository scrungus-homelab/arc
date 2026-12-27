"""Exercise the operator preview renderer without cluster access."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from tools import preview
except ModuleNotFoundError as exc:
    if exc.name not in ("cryptography", "yaml"):
        raise
    preview = None


@unittest.skipUnless(preview, "requires PyYAML and cryptography")
class Preview(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stack = "u" + "d" * 19
        self.base = "a" * 40
        self.source = {
            "targetRevision": self.base,
            "helm": {
                "valuesObject": {
                    "release": self.base,
                    "registry": "registry.example",
                    "gitCA": "Y2E=",
                    "apiPeers": ["192.0.2.1/32"],
                    "enabled": True,
                    "automated": True,
                    "routed": True,
                    "deviceLogin": True,
                    "agentSecrets": True,
                    "gitProjects": {"private": {}},
                    "adminAlerts": True,
                    "grmEnabled": True,
                }
            },
        }
        (self.folder / "revision").write_text("b" * 40)
        for role in preview.IMAGES.values():
            (self.folder / ("pin-" + role)).write_text("sha256:" + "c" * 64)

    def values(self):
        return preview.values(self.source, self.folder, self.base, self.stack)

    def test_pins_and_no_grants(self):
        values = self.values()
        self.assertEqual(values["release"], "b" * 40)
        for key, role in preview.IMAGES.items():
            self.assertEqual(
                values[key], "registry.example/arc/" + role + "@sha256:" + "c" * 64
            )
        for key in ("gitProjects", "adminAlerts", "grmEnabled", "repositories"):
            self.assertNotIn(key, values)
        self.source["targetRevision"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "base changed"):
            self.values()
        self.source["targetRevision"] = self.base
        (self.folder / "pin-controller").write_text("latest")
        with self.assertRaisesRegex(ValueError, "digest"):
            self.values()

    def test_cross_namespace_rejected(self):
        for kind, meta in (
            ("Namespace", {"name": "arc-controller"}),
            ("Role", {"name": "demo", "namespace": "arc-inference"}),
            ("ValidatingAdmissionPolicy", {"name": "arc-claims"}),
        ):
            with self.assertRaisesRegex(ValueError, "unexpected|outside"):
                list(preview.scope([{"kind": kind, "metadata": meta}], self.stack))

    @unittest.skipUnless(shutil.which("helm"), "requires Helm")
    def test_render_and_create_order(self):
        created = []

        def capture(items, dry=False, sensitive=False):
            if not dry:
                created.append([i["kind"] for i in items])

        def output(*cmd, data=None):
            if cmd[0] == "helm":
                return subprocess.check_output(cmd, input=data, text=True)
            if cmd[0] == "skopeo":
                return "b" * 40
            if "applicationset" in cmd:
                return json.dumps(
                    {"spec": {"template": {"spec": {"source": self.source}}}}
                )
            return ""

        with (
            patch.object(preview, "output", output),
            patch.object(preview, "create", capture),
        ):
            preview.launch(self.folder, self.base, True)
            with self.assertRaises(FileExistsError):
                preview.launch(self.folder, self.base, True)
        self.assertEqual(created[0], ["Namespace"] * 3)
        self.assertEqual(set(created[1]), {"Secret"})
        self.assertEqual(created[2].count("ValidatingAdmissionPolicyBinding"), 3)
        self.assertEqual(created[2].count("RoleBinding"), 4)
        self.assertIn("Cluster", created[2])
        self.assertEqual(created[3], ["Deployment"] * 2)

    @unittest.skipUnless(shutil.which("helm"), "requires Helm")
    def test_isolated_bindings(self):
        raw = subprocess.check_output(
            [
                "helm",
                "template",
                "preview",
                "deploy/stack",
                "-n",
                "arc-" + self.stack + "-controller",
                "-f",
                "-",
            ],
            input=json.dumps(self.values()),
            text=True,
        )
        docs = list(preview.scope(preview.yaml.safe_load_all(raw), self.stack))
        self.assertEqual(
            {o["metadata"]["name"] for o in docs if o["kind"] == "Deployment"},
            set(preview.DEPLOYS.values()),
        )
        self.assertTrue(
            all(o["metadata"]["labels"][preview.LABEL] == self.stack for o in docs)
        )
        self.assertNotIn("arc-bootstrap", json.dumps(docs))
        obj = next(o for o in docs if o["kind"] == "ValidatingAdmissionPolicyBinding")
        obj["spec"]["matchResources"]["namespaceSelector"] = {}
        with self.assertRaisesRegex(ValueError, "reaches outside"):
            list(preview.scope([obj], self.stack))
