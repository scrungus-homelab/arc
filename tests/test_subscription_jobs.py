"""Offline transport checks, including re-observation after a controller restart."""

import copy
import runpy
import sys
import tempfile
from pathlib import Path
import unittest
import uuid
from importlib.util import find_spec
from unittest.mock import patch

from app_fixture import HANDSHAKE
from arc_lab.controller import session, mounted, workspace


@unittest.skipUnless(find_spec("psycopg"), "requires controller dependencies")
class SubscriptionJob(unittest.TestCase):
    def setUp(self):
        from arc_lab.controller import live_jobs

        self.request = dict(
            operation=str(uuid.uuid4()),
            role="worker",
            timeout=600,
            model="test", mcp={},
            effort="medium",
            packet=dict(snapshot=dict(files={"source": "x" * 100000})),
        )
        self.body = live_jobs.template(
            "registry.lab/arc/subscription@sha256:" + "a" * 64, self.request,
            dict(manifest="b"*64, workspace=str(uuid.uuid4()))
        )
        self.runtime = live_jobs.Runtime(None, "arc-inference")
        job = copy.deepcopy(self.body)
        self.uid = str(uuid.uuid4())
        job["metadata"]["uid"] = self.uid
        job["status"] = dict(conditions=[dict(type="Complete", status="True")])
        self.record = dict(
            binding=workspace.digest(workspace.encode(self.request)),
            role="worker",
            operation=self.request["operation"],
            state="finished",
            input_tokens=90,
            output_tokens=15,
            receipt="a" * 64,
            value=dict(report="r" * 10000, changes={}, actions=[]),
        )
        self.raw = workspace.encode(self.record)
        message = workspace.encode(dict(binding="b"*64, size=len(self.raw), result=workspace.digest(self.raw)))
        self.pod = dict(
            spec=copy.deepcopy(job["spec"]["template"]["spec"]),
            metadata=dict(
                name="arc-worker-job",
                uid=str(uuid.uuid4()),
                ownerReferences=[dict(controller=True, uid=self.uid)],
            ),
            status=dict(
                containerStatuses=[
                    dict(
                        restartCount=0,
                        state=dict(
                            terminated=dict(exitCode=0, message=message.decode())
                        ),
                    )
                ]
            ),
        )
        self.enterContext(patch.object(self.runtime, "request", return_value=job))
        self.enterContext(patch.object(self.runtime, "pods", return_value=[self.pod]))

    def test_bound_transport(self):
        job = self.body["spec"]
        self.assertEqual(job["activeDeadlineSeconds"], 670)
        spec = job["template"]["spec"]
        self.assertFalse(spec["automountServiceAccountToken"])
        self.assertFalse(spec["hostUsers"])
        self.assertEqual(spec["containers"][0]["args"], ["mounted-v1", "b"*64])
        state, uid, header = self.runtime.observe(self.body, self.uid)
        self.assertEqual((state, uid), ("completed", self.uid))
        self.assertEqual(mounted.check_result(self.request, "b"*64, header, self.raw), self.record)
        with self.assertRaises(ValueError):
            mounted.check_result(self.request, "b"*64, header, self.raw[:-1])

    def test_inline_denied(self):
        from arc_lab.controller import live_jobs
        with self.assertRaises(ValueError):
            live_jobs.template("registry.lab/arc/subscription@sha256:"+"a"*64, self.request, None)
        script = Path(__file__).resolve().parents[1] / "runner/native/turn.py"
        with patch.object(sys, "argv", [str(script), "e30="]), patch.object(sys,"path",sys.path.copy()), self.assertRaises(SystemExit):
            runpy.run_path(str(script), run_name="__main__")

    def test_injected_command_or_changed_job(self):
        self.assertEqual(self.runtime.observe(self.body, "other")[0], "unknown")
        self.pod["spec"]["containers"][0]["command"] = ["sh"]
        self.assertEqual(self.runtime.observe(self.body, self.uid)[0], "unknown")

    def test_entrypoint_to_controller(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "work"
            work.mkdir()
            cli = root / "test_cli.py"
            cli.write_text("""
from pathlib import Path
import json,sys
""" + HANDSHAKE + """
assert Path("source").read_text()=="x"*100000
Path("source").write_text("y"*100000)
emit("item/completed",item=dict(type="agentMessage",text="Revised."))
emit("thread/tokenUsage/updated",tokenUsage=dict(total=dict(inputTokens=90,outputTokens=15,cachedInputTokens=4,reasoningOutputTokens=1)))
emit("turn/completed",turn=dict(id="turn",status="completed"))
""")
            script = Path(__file__).resolve().parents[1] / "runner/native/turn.py"
            args = self.pod["spec"]["containers"][0]["args"]
            with (
                patch.object(session, "WORK", work),
                patch.object(session, "PROFILE", root / "private"),
                patch.object(session, "BASE", [sys.executable, str(cli)]),
                patch.object(session, "preflight"),
                patch("arc_lab.controller.renew.sample_weekly",return_value=None),
                patch("arc_lab.controller.codex_server._grant",return_value=dict(chatgptAccountId="acct",accessToken="fixture")),
                patch.dict(session.ENV),
                patch.object(sys, "argv", [str(script), *args]),
                patch.object(sys, "path", sys.path.copy()),
                patch.object(mounted, "OUTPUT", root),
                patch.object(mounted, "read", return_value=self.request),
                patch.object(session, "scratch_git"),
                patch("arc_lab.controller.mcp.client.ready"),
                patch.object(mounted, "attachments", return_value={}),
                patch.object(Path, "write_bytes", autospec=True) as write,
            ):
                runpy.run_path(str(script), run_name="__main__")
            write.assert_called_once()
            target, message = write.call_args.args
            self.assertEqual(target, Path("/dev/termination-log"))
            self.pod["status"]["containerStatuses"][0]["state"]["terminated"][
                "message"
            ] = message.decode()
            state, _, result = self.runtime.observe(self.body, self.uid)
            self.assertEqual(state, "completed")
            result = mounted.check_result(self.request, "b"*64, result, (root/"result").read_bytes())
            self.assertEqual(result["value"]["changes"], {"source": "y" * 100000})
            for key in (
                "binding",
                "operation",
                "role",
                "input_tokens",
                "output_tokens",
            ):
                self.assertEqual(result[key], self.record[key])
