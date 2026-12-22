"""Offline transport checks, including re-observation after a controller restart."""

import base64
import copy
import io
import runpy
import sys
import tempfile
from pathlib import Path
import unittest
import uuid
from importlib.util import find_spec
from unittest.mock import patch

from arc_lab.controller import session


@unittest.skipUnless(find_spec("psycopg"), "requires controller dependencies")
class SubscriptionJob(unittest.TestCase):
    def setUp(self):
        from arc_lab.controller import live_jobs

        self.request = dict(
            operation=str(uuid.uuid4()),
            role="worker",
            timeout=600,
            model="test",
            effort="medium",
            packet=dict(snapshot=dict(files={"source": "x" * 100000})),
        )
        self.body = live_jobs.template(
            "registry.lab/arc/subscription@sha256:" + "a" * 64, self.request
        )
        self.runtime = live_jobs.Runtime(None, "arc-inference")
        job = copy.deepcopy(self.body)
        self.uid = str(uuid.uuid4())
        job["metadata"]["uid"] = self.uid
        job["status"] = dict(conditions=[dict(type="Complete", status="True")])
        self.record = dict(
            binding=job["metadata"]["annotations"]["arc.io/spec"],
            role="worker",
            operation=self.request["operation"],
            state="finished",
            input_tokens=90,
            output_tokens=15,
            receipt="a" * 64,
            value=dict(report="r" * 10000, changes={}, actions=[]),
        )
        message, self.frame = session.delivery(self.record)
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
        self.logs = self.enterContext(
            patch.object(self.runtime, "payload", return_value=self.frame)
        )

    def test_bound_transport(self):
        job = self.body["spec"]
        self.assertEqual(job["activeDeadlineSeconds"], 670)
        spec = job["template"]["spec"]
        self.assertFalse(spec["automountServiceAccountToken"])
        self.assertFalse(spec["hostUsers"])
        (arg,) = spec["containers"][0]["args"]
        self.assertLessEqual(len(arg), 120000)
        self.assertEqual(session.unpack(base64.b64decode(arg)), self.request)
        state, uid, result = self.runtime.observe(self.body, self.uid)
        self.assertEqual((state, uid), ("completed", self.uid))
        self.assertEqual(result["value"], self.record["value"])
        self.assertEqual(result["receipt"], self.record["receipt"])

    def test_missing_or_corrupt_payload_never_discards_usage(self):
        self.logs.return_value = self.frame[:-10]
        for error in (None, PermissionError()):
            self.logs.side_effect = error
            result = self.runtime.observe(self.body, self.uid)[2]
            self.assertEqual(result["state"], "failed")
            self.assertNotIn("value", result)
            self.assertEqual(result["input_tokens"], 90)
            self.assertEqual(result["receipt"], self.record["receipt"])

    def test_injected_command_or_changed_job(self):
        self.assertEqual(self.runtime.observe(self.body, "other")[0], "unknown")
        self.pod["spec"]["containers"][0]["command"] = ["sh"]
        self.assertEqual(self.runtime.observe(self.body, self.uid)[0], "unknown")
        self.logs.assert_not_called()

    def test_entrypoint_to_controller(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "work"
            work.mkdir()
            cli = root / "test_cli.py"
            cli.write_text("""
from pathlib import Path
import json,sys
sys.stdin.read()
assert Path("source").read_text()=="x"*100000
Path("source").write_text("y"*100000)
for event in [
    dict(type="thread.started",thread_id="private"),
    dict(type="turn.started"),
    dict(type="item.completed",item=dict(type="agent_message",text="Revised.")),
    dict(type="turn.completed",usage=dict(input_tokens=90,output_tokens=15))]:
    print(json.dumps(event))
""")
            script = Path(__file__).resolve().parents[1] / "runner/native/turn.py"
            args = self.pod["spec"]["containers"][0]["args"]
            buffer = io.BytesIO()
            with (
                patch.object(session, "WORK", work),
                patch.object(session, "PROFILE", root / "private"),
                patch.object(session, "BASE", [sys.executable, str(cli)]),
                patch.object(session, "preflight"),
                patch.dict(session.ENV),
                patch.object(sys, "argv", [str(script), *args]),
                patch.object(sys, "path", sys.path.copy()),
                patch.object(sys, "stdout", io.TextIOWrapper(buffer)),
                patch.object(Path, "write_bytes", autospec=True) as write,
            ):
                runpy.run_path(str(script), run_name="__main__")
                self.logs.return_value = buffer.getvalue()
            write.assert_called_once()
            target, message = write.call_args.args
            self.assertEqual(target, Path("/dev/termination-log"))
            self.pod["status"]["containerStatuses"][0]["state"]["terminated"][
                "message"
            ] = message.decode()
            state, _, result = self.runtime.observe(self.body, self.uid)
            self.assertEqual(state, "completed")
            self.assertEqual(result["value"]["changes"], {"source": "y" * 100000})
            for key in (
                "binding",
                "operation",
                "role",
                "input_tokens",
                "output_tokens",
            ):
                self.assertEqual(result[key], self.record[key])
