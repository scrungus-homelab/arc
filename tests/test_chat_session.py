import base64
import fcntl
import hashlib
import json
import shutil
import tempfile
import threading
import unittest
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from arc_lab.controller import (
    chat_session as chat,
    codex_server,
    device,
    renew,
    session,
    subscription,
)
from test_app_usage import ResponsesFixture


def uid():
    return str(uuid.uuid4())


class Chat(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.profile = self.root / "private"
        self.profile.mkdir()
        self.enterContext(patch.object(session, "PROFILE", self.profile))
        self.scope = uid()
        self.runtime = self.enterContext(chat.Conversation(self.scope))
        self.runtime.process = object()
        self.runtime.managed = True
        self.runtime.thread = "fake"
        self.runtime.account = "fixture"
        self.write("A")
        self.runtime.access_hash = chat._digest(chat._grant())

    def write(self, access, account="fixture"):
        (self.profile / "auth.json").write_text(
            json.dumps(
                dict(
                    tokens=dict(
                        account_id=account,
                        access_token=access,
                        refresh_token="never-forward",
                    )
                )
            )
        )

    def test_chat_requests_native_search_without_shell_access(self):
        self.runtime.identity = "fixture"
        self.runtime.root.mkdir(parents=True)
        self.runtime.resume = None
        with patch.object(subscription, "inspect", return_value="session_detected"), patch.object(
            self.runtime, "start"
        ) as start:
            self.runtime._start()
        args = start.call_args.args[0]
        self.assertIn('web_search="live"', args)
        for option in ("shell_tool", "unified_exec"):
            self.assertEqual(args[args.index(option) - 1], "--disable")

    def test_chat_pending_does_not_prevent_managed_renewal(self):
        with (
            patch.object(self.runtime, "_reply", side_effect=TimeoutError),
            self.assertRaises(TimeoutError),
        ):
            self.runtime.reply(uid(), "lost", allowance=100)
        with patch.object(
            subscription, "inspect", return_value="login_required"
        ) as check:
            self.assertEqual(renew.run("e" * 64), "login_required")
            check.assert_called_once()

    def test_device_change_is_exclusive(self):
        with chat._exclusive(self.runtime.root):
            with self.assertRaises(BlockingIOError):
                device.profile("disconnect", None, "c" * 64)
            with self.assertRaises(BlockingIOError):
                self.runtime.reply(uid(), "second chat", allowance=100)
        self.assertEqual(chat._grant()["accessToken"], "A")

    def test_no_chat_spend_on_unavailable_login(self):
        (self.profile / "auth.json").unlink()
        with self.assertRaises(chat.RenewalRequired):
            self.runtime.reply(uid(), "question", allowance=100)
        self.assertFalse(
            (self.runtime.root / "usage.db").exists()
            and (self.runtime.root / "usage.db").stat().st_size
        )

    def test_changed_token_only(self):
        rpc = dict(
            id=99,
            method="account/chatgptAuthTokens/refresh",
            params=dict(previousAccountId="fixture"),
        )
        self.runtime.refreshed = False

        def receive():
            self.runtime.buffer = session.encode(rpc) + b'\n{"id":1}\n'
            return self.runtime._receive()

        with patch.object(self.runtime, "_send") as send:
            with self.assertRaises(chat.RenewalRequired):
                receive()
            self.write("B")
            self.assertEqual(receive(), dict(id=1))
            send.assert_called_once_with(
                dict(id=99, result=dict(accessToken="B", chatgptAccountId="fixture"))
            )
            self.write("C", "other")
            self.runtime.refreshed = False
            with self.assertRaises(chat.RenewalRequired):
                receive()
            with self.assertRaises(chat.RenewalRequired):
                self.runtime._login()

    def test_watchdog_counts_progress_not_heartbeats(self):
        with (
            patch.object(chat.time, "monotonic", return_value=0) as now,
            patch.object(self.runtime, "_send") as send,
        ):
            progress = chat.Progress(self.runtime, lambda used, active: None)
            progress("t", "turn/started")
            for ts in [150, 300, 450, 600]:
                now.return_value = ts
                progress("t", "item/agentMessage/delta", {"delta": "ok"})
            send.assert_not_called()
            now.return_value = 850
            progress()
            send.assert_not_called()
            now.return_value = 905
            progress()
            self.assertEqual(progress.reason, "inactive")
            self.assertEqual(send.call_args.args[0]["method"], "turn/interrupt")
            now.return_value = 908
            progress()
            send.assert_called_once()

    def test_unresolved_charge_isolated(self):
        with patch.object(self.runtime, "_reply", side_effect=TimeoutError) as run:
            op = uid()
            with self.assertRaises(TimeoutError):
                self.runtime.reply(op, "question", allowance=100)
            with self.assertRaisesRegex(RuntimeError, "unresolved chat"):
                self.runtime.reply(op, "question", allowance=100)
            run.assert_called_once()
            run.side_effect = None
            run.return_value = dict(
                state="finished",
                text="fresh",
                usage=dict(input_tokens=1, output_tokens=2),
            )
            self.assertEqual(
                self.runtime.reply(uid(), "next", allowance=100)["text"], "fresh"
            )
            with self.assertRaisesRegex(RuntimeError, "unresolved chat"):
                chat.lookup(self.scope, op)
        self.assertFalse((self.root / "turns/pending").exists())
        with (
            patch.object(session, "preflight"),
            patch.object(session, "stage"),
            patch.object(session, "scratch_git"),
            patch.object(session, "BASE", session.BASE.copy()),
            patch("arc_lab.controller.mcp.client.ready"),
            patch("arc_lab.controller.mounted.attachments", return_value={}),
            patch.object(codex_server, "research", return_value=([], 1)),
            patch("arc_lab.controller.renew.sample_weekly", return_value=None),
            patch.object(session, "result", return_value=dict(state="finished")),
        ):
            spec = dict(
                role="mastermind",
                operation=uid(),
                model="test",
                effort="low",
                timeout=10,
                packet=dict(snapshot=dict(files={})),
            )
            self.assertEqual(session.execute(dict(spec, mcp={}), mounted_key="f"*64)["state"], "finished")

    @unittest.skipUnless(shutil.which("codex"), "Codex CLI unavailable")
    def test_app_server(self):
        # Inert claims for the local client parser. No login or remote traffic.
        claims = {
            "sub": "synthetic",
            "exp": 4102444800,
            "email": "test@example.invalid",
            "https://api.openai.com/auth": {
                "chatgpt_account_id": "fixture",
                "chatgpt_plan_type": "plus",
            },
        }
        self.write(
            "fixture."
            + base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
            + ".fixture"
        )
        server = self.enterContext(
            ThreadingHTTPServer(("127.0.0.1", 0), ResponsesFixture)
        )
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        args = [
            shutil.which("codex"),
            *session.BASE[1:-2],
            "-c",
            'model_provider="fixture"',
            "-c",
            'model_providers.fixture.name="fixture"',
            "-c",
            f'model_providers.fixture.base_url="http://127.0.0.1:{server.server_port}/v1"',
            "-c",
            'model_providers.fixture.wire_api="responses"',
        ]
        turns = self.root / "turns"
        turns.mkdir()
        lock = self.enterContext((turns / "lock").open("a"))
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        pending = turns / "pending"
        pending.write_bytes(b"active research")
        with self.assertRaises(BlockingIOError):
            renew.run("a" * 64)
        from arc_lab.controller.mcp import registry

        chat_bridge = self.root / "chat_bridge.py"
        chat_bridge.write_text(
            f"import sys; sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})\n"
            "from arc_lab.controller.mcp.stdio import serve\n"
            "serve(sys.stdin.buffer, sys.stdout, 'chat_knowledge', lambda body: {})\n"
        )
        original = registry.launcher

        def launch(role):
            return [arg.replace("/opt/arc/mcp_stdio.py", str(chat_bridge)) for arg in original(role)]

        operation = uid()
        with (
            patch.object(registry, "launcher", launch),
            patch.object(session, "BASE", args),
            patch.dict(
                session.ENV, HTTPS_PROXY="http://127.0.0.1:1", NO_PROXY="127.0.0.1"
            ),
            patch.object(subscription, "inspect", return_value="session_detected"),
            chat.Conversation(self.scope) as c,
        ):
            c.monitor = chat.Progress(c, lambda used, active: None)
            c.tools = "chat_knowledge"
            a = c.reply(operation, "hello", allowance=96)
            self.assertEqual(c.monitor.used, 48)
            self.assertEqual(a["text"], "ok")
            self.assertEqual(a, c.reply(operation, "hello", allowance=96))
            with self.assertRaisesRegex(ValueError, "conflict"):
                c.reply(operation, "changed", allowance=96)
            self.write(chat._grant()["accessToken"].replace(".fixture", ".renewed"))
            c.monitor = chat.Progress(c, lambda used, active: None)
            c.images = [
                "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwC"
                "AAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
            ]
            b = c.reply(uid(), "next", allowance=96)
            self.assertIn(b"input_image", server.last_body)
            c.images = []
            self.assertEqual(a["thread"], b["thread"])
            self.assertNotEqual(a["turn"], b["turn"])
            self.assertEqual(a["usage"], b["usage"])
            self.assertEqual(chat.counts(b["usage"]), (37, 11))
            with self.assertRaisesRegex(RuntimeError, "exhausted"):
                c.reply(uid(), "again", allowance=96)
            c.resources.close()
            with chat.Conversation(self.scope) as resumed:
                resumed.tools = "chat_knowledge"
                resumed.monitor = chat.Progress(resumed, lambda used, active: None)
                resumed.bootstrap = ["must not replay history"]
                third = resumed.reply(uid(), "follow up", allowance=144)
                self.assertEqual(third["thread"], a["thread"])
                self.assertEqual(third["usage"], a["usage"])
                self.assertEqual(resumed.monitor.used, 48)
                self.assertIn(b"hello", server.last_body)
                self.assertNotIn(b"must not replay history", server.last_body)
            # Start the research role with its actual stdio tool catalog. Replace
            # only the image-specific entrypoint and its HTTPS callback.
            work = self.root / "work"
            work.mkdir()
            bridge = self.root / "bridge.py"
            bridge.write_text(
                f"import sys; sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})\n"
                "from arc_lab.controller.mcp.stdio import serve\n"
                "serve(sys.stdin.buffer, sys.stdout, 'worker', lambda body: {})\n"
            )
            args = [
                a.replace("/opt/arc/mcp_stdio.py", str(bridge))
                for a in original("worker")
            ]
            with (
                patch.object(registry, "launcher", return_value=args) as launch,
                patch.object(session, "WORK", work),
                patch.dict(session.ENV, HOME=str(work), TMPDIR=str(work)),
            ):
                spec = dict(
                    role="worker",
                    mcp={},
                    timeout=60,
                    effort="low",
                    model="subscription-default",
                    packet=dict(snapshot=dict(files={})),
                )
                events, code = codex_server.research(spec)
                launch.assert_called_once_with("worker")
                record = session.result(events, code, {})
                self.assertEqual(record["state"], "finished", record)
                self.assertEqual(record["input_tokens"], 37)
                self.assertEqual(record["value"]["report"], "ok")
                self.assertNotEqual(
                    record["receipt"], hashlib.sha256(a["thread"].encode()).hexdigest()
                )
        with chat.Conversation(self.scope) as fresh:
            self.assertEqual(fresh.reply(operation, "hello", allowance=96), a)
            self.assertIsNone(fresh.process)
        self.assertEqual(pending.read_bytes(), b"active research")
