import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from arc_lab.controller import session


class Session(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.spec = dict(operation=str(uuid.uuid4()), role="mastermind", model="test",
                         effort="low", packet={"objective":"fixture"}, timeout=20)
        self.events = [
            dict(type="thread.started", thread_id="private"),
            dict(type="turn.started"),
            dict(type="item.completed", item=dict(type="agent_message", text='{"direction":"lower"}')),
            dict(type="turn.completed", usage=dict(input_tokens=30, output_tokens=4))]
        self.enterContext(patch.object(session, "PROFILE", Path(tmp.name) / "private"))
        self.ready = self.enterContext(patch.object(session, "preflight"))
        self.launch = self.enterContext(patch.object(session, "invoke", return_value=(self.events, 0)))

    def test_repeat_after_restart(self):
        receipt = session.execute(self.spec)
        self.assertEqual(receipt["state"], "finished")
        self.assertNotIn("private", json.dumps(receipt))
        self.assertEqual(session.execute(self.spec), receipt)
        with self.assertRaises(ValueError):
            session.execute(dict(self.spec, packet={}))
        self.launch.assert_called_once()

    def test_lost_delivery(self):
        self.launch.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            session.execute(self.spec)
        for role in ["mastermind", "worker"]:
            with self.assertRaisesRegex(RuntimeError, "unresolved"):
                session.execute(dict(self.spec, role=role))
        self.launch.assert_called_once()

    def test_missing_receipt(self):
        self.launch.return_value = self.events[:-1], 0
        self.assertEqual(session.execute(self.spec)["state"], "unknown")
        with self.assertRaises(RuntimeError):
            session.execute(self.spec)
        self.launch.assert_called_once()

    def test_no_login_or_unapproved_inputs(self):
        with self.assertRaises(ValueError):
            session.execute(dict(self.spec, api_key="unsupported"))
        self.ready.side_effect = RuntimeError("login_required")
        with self.assertRaises(RuntimeError):
            session.execute(self.spec)
        self.launch.assert_not_called()

    def test_output_failure_keeps_accounting(self):
        self.events[2]["item"]["text"] = "not structured"
        failed = session.execute(self.spec)
        self.assertEqual(failed["state"], "failed")
        self.assertEqual(failed["input_tokens"], 30)
        self.assertNotIn("value", failed)

    def test_exclusive_writer(self):
        def nested(spec):
            with self.assertRaises(BlockingIOError):
                session.execute(dict(spec, role="worker"))
            return self.events, 0
        self.launch.side_effect = nested
        self.assertEqual(session.execute(self.spec)["state"], "finished")
