import threading
import unittest
from unittest.mock import Mock, patch

from arc_lab.controller import device, pairing

STATE = "A" * 43
URL = (
    "https://auth.openai.com/oauth/authorize?response_type=code&code_challenge_method=S256"
    "&code_challenge=example&redirect_uri=http%3A%2F%2F127.0.0.1%3A1455%2Fauth%2Fcallback&state="
    + STATE
)


class Browser(unittest.TestCase):
    def test_strict_callback(self):
        for url in (
            URL.replace("127.0.0.1", "example.org"),
            URL.replace("1455", "80"),
            URL.replace("auth.openai.com", "example.org"),
            URL + "&state=other",
        ):
            with self.assertRaises(ValueError):
                device.browser_challenge(url)
        with patch.object(device.http.client, "HTTPConnection") as client:
            client.return_value.getresponse.return_value.status = 200
            device.forward(URL, dict(state=STATE, code="example"))
            client.assert_called_once_with("127.0.0.1", 1455, timeout=20)
            client.return_value.request.assert_called_once_with(
                "GET", "/auth/callback?state=" + STATE + "&code=example"
            )

    def test_browser_binding(self):
        ready = threading.Event()
        driver = Mock()
        flow = pairing.Pairing(driver, "example")
        if flow.worker:
            flow.worker.join(1)
        flow.state = "disconnected"
        self.addCleanup(flow.close)

        def run(image, mode, cancel, publish):
            if mode == "probe":
                return "a" * 64
            self.assertEqual(mode, "browser")
            publish(device.browser_challenge(URL))
            ready.set()
            self.assertTrue(cancel.reply_ready.wait(3))
            self.assertEqual(cancel.reply, {"code": "test", "state": STATE})
            return True

        driver.run.side_effect = run
        _, start = flow.call("/codex/browser", {})
        self.assertTrue(ready.wait(2))
        data = dict(start, code="test", state=STATE)
        for wrong in (
            dict(data, handle="other"),
            dict(data, state="other"),
            dict(data, code="x&bad=1"),
        ):
            self.assertEqual(flow.call("/codex/callback", wrong)[0], 409)
        self.assertEqual(flow.call("/codex/callback", data)[0], 202)
        self.assertEqual(flow.call("/codex/callback", data)[0], 409)
        if flow.worker:
            flow.worker.join(1)
        self.assertEqual(flow.state, "connected")
