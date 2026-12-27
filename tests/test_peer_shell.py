import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from arc_lab.controller.mcp import client, registry
from runner.environment import peer_shell as shell
from runner.environment.service import receipt, REPO


class Access(unittest.TestCase):
    def test_machine_routes_only(self):
        machine = dict(
            ID="example",
            OS="linux",
            DNSName="lab.example.ts.net.",
            InNetworkMap=True,
            TailscaleIPs=[
                "100.64.0.1",
                "100.64.0.2",
                "fd7a:115c:a1e0::45",
                "100.100.100.100",
                "fd7a:115c:a1e0::53",
                "10.0.0.1",
                "192.0.2.1",
                "169.254.169.254",
            ],
        )
        state = dict(
            Self=dict(Online=True, TailscaleIPs=["100.64.0.1"]),
            BackendState="Running",
            MagicDNSSuffix="example.ts.net",
            Peer={
                "machine": machine,
                "withdrawn": dict(machine, InNetworkMap=False),
                "service": dict(machine, OS=""),
            },
        )
        result = shell.peers(state)
        self.assertEqual(set(result), {"100.64.0.2", "fd7a:115c:a1e0::45"})
        self.assertEqual(result["100.64.0.2"][1], ("lab.example.ts.net", "lab"))
        rules = shell.firewall(result)
        self.assertIn(b"policy drop", rules)
        self.assertIn(b"tcp, udp", rules)
        self.assertNotIn(b"100.64.0.1", rules)
        for invalid in (
            dict(state, BackendState="Stopped"),
            dict(state, Peer={}),
            dict(state, Peer=dict(first=machine, second=machine)),
        ):
            with self.assertRaises(ValueError):
                shell.peers(invalid)

    def test_image_receipts_are_private(self):
        base = REPO + "@sha256:" + "a" * 64
        target = REPO + "@sha256:" + "b" * 64
        task = dict(campaign="research", recipe="d" * 64, image=target)
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            file = receipt(root, "one", "research", task["recipe"])
            file.parent.mkdir(parents=True)
            file.write_text("b" * 64)
            self.assertEqual(shell.image(root, "one", base, task), target)
            for ns, job in [
                ("two", task),
                ("one", dict(task, campaign="other")),
                ("one", dict(task, image="untrusted")),
            ]:
                with self.assertRaises((FileNotFoundError, ValueError)):
                    shell.image(root, ns, base, job)

    def test_offline_product_command(self):
        with patch.object(shell, "run") as run, patch.object(shell.subprocess, "run"):
            with shell.sandbox("base", None):
                args = run.call_args.args
                self.assertIn("--network=none", args)
                self.assertFalse(any(arg.startswith("--dns") for arg in args))
                self.assertIn("--read-only", args)
                self.assertIn("--cpus=1", args)
                self.assertIn("--memory=512m", args)
            run.assert_called_once()

    def test_no_automatic_replay(self):
        for name in ("campaign.shell", "environment.request"):
            with patch.object(client, "post", side_effect=OSError) as transport:
                with self.assertRaises(OSError):
                    client.chat_read(dict(profile="chat_knowledge"), dict(name=name))
                transport.assert_called_once()

    def test_no_ambient_draft_authority(self):
        for role in ("worker", "mastermind", "analist", "chat_knowledge"):
            registry.check(role, "campaign.shell", dict(script="true"))
        with self.assertRaises(ValueError):
            registry.check("chat_draft", "campaign.shell", dict(script="true"))
        for key in ("image", "profile", "campaign", "environment"):
            with self.assertRaises(ValueError):
                registry.check(
                    "worker", "campaign.shell", dict(script="true", **{key: "other"})
                )
