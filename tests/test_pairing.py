import io
import json
import os
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from arc_lab.controller import device, pairing

IMAGE = "registry.lab/arc/subscription@sha256:" + "a" * 64
CODE = "FAKE-0000"
BINDING = ["login-v1", "connect", "b" * 64, "test-inference", "job", "pod"]


class Device(unittest.TestCase):
    def setUp(self):
        self.driver = Mock()
        self.driver.run.return_value = False
        self.now = 0
        self.flow = pairing.Pairing(self.driver, IMAGE, lambda: self.now)
        self.addCleanup(self.flow.close)
        self.wait()

    def wait(self):
        worker = self.flow.worker
        if worker:
            worker.join(3)
        self.assertIsNone(self.flow.worker)

    def call(self, name, data=None):
        return self.flow.call("/codex/" + name, {} if data is None else data)

    def test_dispatch_requires_exclusive_connected_profile(self):
        tick = Mock()
        self.assertFalse(self.flow.dispatch(tick))
        self.flow.state = "connected"
        self.assertTrue(self.flow.dispatch(tick))
        self.flow.worker = Mock()
        self.assertFalse(self.flow.dispatch(tick))
        self.flow.worker = None
        tick.assert_called_once()

    def test_probe_is_bound_to_profile_and_namespace(self):
        from unittest.mock import patch
        from arc_lab.controller import codex_server
        def probe(namespace,account):
            channel=Mock()
            channel.getpeercert.return_value={"subjectAltName":[("DNS","arc-scheduler")]}
            binding=["login-v1","probe","a"*64,namespace,"job","pod"]
            with patch.object(device,"receive",return_value={"start":binding}), patch.object(
                device,"send") as send, patch.object(codex_server,"_grant",return_value={"chatgptAccountId":account,"accessToken":"never-export"}):
                device.serve(channel,binding,lambda *args: True)
                result=send.call_args.args[1]
            self.assertEqual(set(result),{"connected","subject"})
            self.assertRegex(result["subject"],"^[0-9a-f]{64}$")
            with patch.object(pairing,"receive",side_effect=[binding,result]),patch.object(pairing,"send"):
                return pairing.exchange(channel,binding,pairing.Cancellation(),Mock())
        self.assertEqual(probe("one","same"),probe("one","same"))
        self.assertNotEqual(probe("one","same"),probe("two","same"))
        self.assertNotEqual(probe("one","same"),probe("one","changed"))
        self.flow.state="connected"
        self.flow.subject="current"
        self.assertFalse(self.flow.dispatch(self.fail,("connected","stale")))
        self.assertNotIn("subject",self.call("status")[1])

    def test_flow(self):
        self.assertEqual(self.call("connect", {"profile": "other"})[0], 409)
        sent, finish = threading.Event(), threading.Event()

        def run(image, mode, cancel, publish):
            if mode == "connect":
                publish(dict(code=CODE, url=device.URL))
                sent.set()
                finish.wait(2)
            return "a" * 64 if mode != "disconnect" else False

        self.driver.run.side_effect = run
        status, attempt = self.call("connect")
        self.assertEqual(status, 202)
        self.assertTrue(sent.wait(2))
        self.assertEqual(self.call("connect")[0], 409)
        self.assertEqual(self.call("disconnect")[0], 409)
        self.assertEqual(self.call("progress", {"handle": "wrong"})[0], 409)
        self.assertEqual(self.call("progress", attempt)[1]["code"], CODE)
        self.assertNotIn(
            CODE, json.dumps([pairing.login_job(IMAGE), self.call("status")])
        )
        finish.set()
        self.wait()
        self.assertEqual(self.call("progress", attempt)[1]["state"], "connected")
        self.assertEqual(self.call("progress", attempt)[0], 409)
        self.assertEqual(self.call("disconnect")[0], 202)
        self.wait()
        self.assertEqual(self.flow.state, "disconnected")
        self.assertEqual(
            [a.args[1] for a in self.driver.run.call_args_list],
            ["probe", "connect", "probe", "disconnect"],
        )

    def test_another_tab_can_only_cancel_the_observed_attempt(self):
        def run(image, mode, cancel, publish):
            if mode == "probe":
                return False
            publish(dict(code=CODE, url=device.URL))
            cancel.wait(3)
            raise TimeoutError

        self.driver.run.side_effect = run
        first = self.call("connect")[1]
        status = self.call("status")[1]
        self.assertEqual(status["method"], "connect")
        self.assertNotIn("handle", status)
        self.assertNotIn(CODE, json.dumps(status))
        ref = dict(attempt=status["attempt"])
        self.assertEqual(self.call("progress", ref)[0], 409)
        self.assertEqual(self.call("cancel", {})[0], 409)
        self.assertEqual(self.call("cancel", ref)[0], 202)
        self.wait()
        self.assertEqual(self.call("status")[1]["state"], "disconnected")
        self.assertEqual(self.call("progress", first)[0], 409)
        second = self.call("connect")[1]
        self.assertEqual(self.call("cancel", ref)[0], 409)
        self.assertEqual(self.call("cancel", second)[0], 202)
        self.wait()

    def test_expiry_and_cancel(self):
        def run(image, mode, cancel, publish):
            if mode == "probe":
                return False
            cancel.wait(2)
            raise TimeoutError

        self.driver.run.side_effect = run
        attempt = self.call("connect")[1]
        self.now = 301
        self.flow.tick()
        self.wait()
        self.assertEqual(self.call("progress", attempt)[1]["state"], "disconnected")
        self.driver.run.side_effect = None
        self.call("disconnect")
        self.wait()
        self.driver.run.side_effect = run
        attempt = self.call("connect")[1]
        self.assertEqual(self.call("cancel", attempt)[0], 202)
        self.wait()
        self.assertEqual(self.flow.state, "disconnected")
        self.assertEqual(self.call("progress", attempt)[0], 409)

    def test_missing_driver_and_lost_completion(self):
        self.assertEqual(
            pairing.Pairing(None, IMAGE).call("/codex/connect", {})[0], 503
        )
        self.driver.run.side_effect = [True, False]
        attempt = self.call("connect")[1]
        self.wait()
        self.assertEqual(self.call("progress", attempt)[1]["state"], "error")
        self.assertEqual(self.call("connect")[0], 409)

    def test_retry_checks_profile_without_logout(self):
        self.assertEqual(self.call("probe")[0], 409)
        self.flow.state = "error"
        self.assertEqual(self.call("probe", {"handle": "stale"})[0], 409)
        self.assertEqual(self.call("probe")[0], 202)
        self.wait()
        self.assertEqual(self.flow.state, "disconnected")
        self.assertEqual([call.args[1] for call in self.driver.run.call_args_list], ["probe", "probe"])

    def test_reject_wrong_job_or_profile(self):
        runtime = Mock(namespace="test-inference")
        runtime.dispatch.return_value = str(pairing.uuid.uuid4())
        runtime.request.side_effect = [{"items": []}, {"metadata": {"uid": "other"}}]
        with self.assertRaises(ValueError):
            pairing.Driver(runtime).run(
                IMAGE, "connect", pairing.Cancellation(), Mock()
            )
        runtime.pods.assert_not_called()
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            device.session, "PROFILE", Path(tmp) / "private"
        ):
            (Path(tmp) / "turns").mkdir()
            with (Path(tmp) / "turns/lock").open("a") as lock:
                device.fcntl.flock(lock, device.fcntl.LOCK_EX)
                with self.assertRaises(BlockingIOError):
                    device.profile("connect", None, "a" * 64)


class Transport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)

        def openssl(*args):
            subprocess.run(
                ["openssl", *args],
                cwd=tmp.name,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        openssl(
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:P-256",
            "-nodes",
            "-subj",
            "/CN=test-ca",
            "-addext",
            "keyUsage=critical,keyCertSign,cRLSign",
            "-keyout",
            "ca.key",
            "-out",
            "ca.crt",
        )
        cls.contexts = []
        for server, name in [
            (True, "arc-pairing"),
            (False, "arc-scheduler"),
            (False, "other"),
        ]:
            openssl(
                "req",
                "-new",
                "-newkey",
                "ec",
                "-pkeyopt",
                "ec_paramgen_curve:P-256",
                "-nodes",
                "-subj",
                "/CN=" + name,
                "-keyout",
                "tls.key",
                "-out",
                "leaf.csr",
            )
            (Path(tmp.name) / "ext").write_text("subjectAltName=DNS:" + name + "\n")
            openssl(
                "x509",
                "-req",
                "-in",
                "leaf.csr",
                "-CA",
                "ca.crt",
                "-CAkey",
                "ca.key",
                "-CAcreateserial",
                "-extfile",
                "ext",
                "-out",
                "tls.crt",
            )
            with patch.object(device.transfer, "CERTS", Path(tmp.name)):
                cls.contexts.append(device.transfer.context(server))

    def transact(self, run, binding=BINDING, client=1, fail=False):
        left, right = socket.socketpair()
        left.settimeout(3)
        right.settimeout(3)
        errors = []

        def server():
            try:
                with self.contexts[0].wrap_socket(left, server_side=True) as sock:
                    device.serve(sock, BINDING, run)
            except Exception as exc:
                errors.append(type(exc))

        thread = threading.Thread(target=server)
        thread.start()
        try:
            with self.contexts[client].wrap_socket(
                right, server_hostname="arc-pairing"
            ) as sock:
                events = []
                if fail:
                    with self.assertRaises((ValueError, OSError)):
                        pairing.exchange(
                            sock, binding, pairing.Cancellation(), events.append
                        )
                else:
                    self.assertTrue(
                        pairing.exchange(
                            sock, binding, pairing.Cancellation(), events.append
                        )
                    )
                    self.assertEqual(events, [dict(code=CODE, url=device.URL), None])
        finally:
            thread.join(4)
        self.assertFalse(thread.is_alive())
        if not fail:
            self.assertEqual(errors, [])

    def test_crossed_destination(self):
        run = Mock()
        for i in (2, 3, 4, 5):
            wrong = BINDING.copy()
            wrong[i] = "different"
            self.transact(run, wrong, fail=True)
        self.transact(run, client=2, fail=True)
        run.assert_not_called()

    def test_cli_exchange(self):
        for login_id in ("matching", "stale", None):
            messages = [
                dict(id=1, result={}),
                dict(
                    id=2,
                    result=dict(
                        type="chatgptDeviceCode",
                        loginId="matching",
                        verificationUrl=device.URL,
                        userCode=CODE,
                        private="ignored",
                    ),
                ),
                dict(
                    method="account/login/completed",
                    params=dict(success=True, loginId=login_id),
                ),
            ]

            def run(mode, channel, key):
                with subprocess.Popen(
                    [
                        sys.executable,
                        "-c",
                        "import sys;sys.stdout.write(sys.argv[1])",
                        "\n".join(map(json.dumps, messages)) + "\n",
                    ],
                    stdout=subprocess.PIPE,
                ) as child:
                    child.stdin = io.BytesIO()
                    device.login(child, channel, time.monotonic() + 2)
                device.send(channel, {"verified": True})
                return device.receive(channel) == {"commit": key}

            self.transact(run, fail=login_id != "matching")

    def test_end_to_end_profile_and_cleanup(self):
        # Only the CLI boundary is replaced. Exercise the real profile lock,
        # launcher, challenge exchange, acknowledgement and second probe.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            private = root / "private"
            cli = root / "cli"
            cli.write_text("""#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
auth=Path(os.environ["CODEX_HOME"])/"synthetic"
if sys.argv[-1]=="logout":
    auth.unlink()
    sys.exit()
def get(method):
    req=json.loads(input())
    assert req["method"]==method
    return req
def send(**obj):
    print(json.dumps(obj),flush=True)
get("initialize")
send(id=1,result={})
get("initialized")
assert get("account/login/start")["params"]=={"type":"chatgptDeviceCode"}
send(id=2,result=dict(type="chatgptDeviceCode",verificationUrl="https://auth.openai.com/codex/device",
                      userCode="FAKE-0000",loginId="operation"))
auth.touch()
send(method="account/login/completed",params=dict(loginId="operation",success=True))
""")
            cli.chmod(0o700)

            def inspect(binary, home):
                return (
                    "session_detected"
                    if (home / "synthetic").exists()
                    else "login_required"
                )

            with patch.object(device.session, "CLI", cli), patch.object(
                device.session, "PROFILE", private
            ), patch.dict(
                device.session.ENV,
                CODEX_HOME=str(private),
                TMPDIR=str(root / "scratch"),
            ), patch.object(
                device.subscription, "inspect", side_effect=inspect
            ):
                self.transact(device.profile)
                self.assertTrue(device.profile("probe", None, "e" * 64))
                self.assertFalse(device.profile("disconnect", None, "d" * 64))
                self.assertFalse(device.profile("probe", None, "f" * 64))
                with self.assertRaises(FileExistsError):
                    device.profile("connect", None, BINDING[2])
                for path in (root / "turns").iterdir():
                    self.assertEqual(path.read_bytes(), b"")
                with patch.object(
                    device, "login", side_effect=device.Abandoned
                ), self.assertRaises(device.Abandoned):
                    device.profile("connect", None, "1" * 64)
                self.assertFalse((root / "turns/pairing-incomplete").exists())
                # Simulate disappearing after the provider stored credentials.
                with patch.object(
                    device, "login", side_effect=OSError
                ), self.assertRaises(OSError):
                    device.profile("connect", None, "c" * 64)
                with self.assertRaises(ValueError):
                    device.profile("probe", None, "e" * 64)
                self.assertFalse(device.profile("disconnect", None, "a" * 64))
                self.assertFalse((root / "turns/pairing-incomplete").exists())
