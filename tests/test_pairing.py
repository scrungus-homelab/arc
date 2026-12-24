import json
import unittest
from unittest.mock import Mock

from arc_lab.controller.pairing import Pairing

IMAGE = "registry.lab/arc/subscription@sha256:" + "a" * 64


class Device(unittest.TestCase):
    def setUp(self):
        self.driver = Mock()
        self.driver.probe.return_value = False
        self.now = 0
        self.flow = Pairing(self.driver, IMAGE, lambda: self.now)

    def start(self):
        status, data = self.flow.call("/codex/connect", {})
        self.assertEqual(status, 202)
        return data

    def test_flow(self):
        self.assertEqual(self.flow.call("/codex/connect", {"profile": "other"})[0], 409)
        self.driver.acquire.return_value = False
        self.assertEqual(self.flow.call("/codex/connect", {})[0], 409)
        self.driver.acquire.return_value = True
        attempt = self.start()
        self.assertEqual(self.flow.call("/codex/connect", {})[0], 409)
        self.assertEqual(self.flow.call("/codex/progress", {})[0], 409)
        job, request = self.driver.start.call_args.args
        self.assertEqual(request["method"], "account/login/start")
        self.driver.poll.return_value = dict(result=dict(type="chatgptDeviceCode",
            verificationUrl="https://auth.openai.com/codex/device", userCode="FAKE-0000",
            other="not-returned"))
        result = self.flow.call("/codex/progress", attempt)[1]
        self.assertEqual(result["code"], "FAKE-0000")
        self.assertNotIn("other", result)
        self.assertNotIn(result["code"], json.dumps([job, self.flow.call("/codex/status", {})]))
        self.assertIn("subscription-profile", json.dumps(job))
        self.driver.poll.return_value = dict(method="account/login/completed", params=dict(success=True))
        self.driver.probe.return_value = True
        self.assertEqual(self.flow.call("/codex/progress", attempt)[1]["state"], "connected")
        self.driver.stop_and_wait.assert_called_once()
        self.assertEqual(self.flow.call("/codex/disconnect", {})[1]["state"], "disconnected")
        self.driver.drain_and_logout.assert_called_once()

    def test_timeout_restart_cancel_and_failure(self):
        attempt = self.start()
        self.now = 301
        self.flow.tick()
        self.driver.stop_and_wait.assert_called_once()
        self.assertEqual(self.flow.call("/codex/progress", attempt)[0], 409)
        self.flow.call("/codex/cancel", self.start())
        stale = self.start()
        self.flow = Pairing(self.driver, IMAGE)
        self.assertEqual(self.driver.stop_orphan.call_count, 2)
        self.assertEqual(self.flow.call("/codex/progress", stale)[0], 409)
        self.driver.start.side_effect = RuntimeError()
        self.assertEqual(self.flow.call("/codex/connect", {})[0], 503)
        self.assertEqual(self.flow.state, "error")
