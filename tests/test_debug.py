"""Offline probes for the optional workspace debug stream."""

import contextlib
import io
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from arc_lab.controller import codex_server, debug, debug_client
from arc_lab.controller.mcp import api
from tools import debug_workspace as operator


class Debug(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp")))
        self.enterContext(patch.object(debug, "ROOT", self.root / "relay"))
        self.enterContext(patch.object(api, "CERTS", self.root))
        self.enterContext(patch.dict(os.environ, ARC_MCP_HOST="test"))
        (self.root / "ca.crt").write_text("fake")

    @contextlib.contextmanager
    def relay(self):
        r, w = os.pipe()
        output = io.BytesIO()
        with os.fdopen(r, "rb") as source:
            t = threading.Thread(target=debug.relay, args=(30, source, output))
            t.start()
            try:
                for _ in range(100):
                    if debug.active():
                        break
                    time.sleep(0.01)
                self.assertTrue(debug.active())
                yield output
            finally:
                os.close(w)
                t.join(2)
                self.assertFalse(t.is_alive())
        self.assertIsNone(debug.active())

    def test_off_lease_and_auth(self):
        off = {}
        api.configure(off)
        self.assertNotIn("debug", off["mcp"])
        with patch.object(debug_client, "Recorder") as recorder:
            with debug_client.recording(object(), off["mcp"]):
                pass
            recorder.assert_not_called()
        with self.relay() as archive:
            request = {}
            api.configure(request)
            config = request["mcp"]
            body = {"run": config["debug"], "batch": [{"kind": "test"}]}
            with (
                patch.object(api, "chat_grant", return_value=None),
                patch.object(api, "research_turn", return_value=None),
            ):
                self.assertFalse(debug.receive(None, config["token"], body))
            with patch.object(api, "chat_grant", return_value={"request": "chat1"}):
                self.assertTrue(debug.receive(None, config["token"], body))
                debug.tool(
                    None,
                    config["token"],
                    {"ready": True},
                    {"environment": {"x": "hidden"}},
                )
            for _ in range(100):
                if b"chat1" in archive.getvalue():
                    break
                time.sleep(0.01)
            self.assertIn(b"chat1", archive.getvalue())
            self.assertNotIn(b"hidden", archive.getvalue())
        self.assertFalse(debug.receive(None, config["token"], body))
        with self.relay():
            self.assertFalse(debug.receive(None, config["token"], body))

    def test_mcp_capture_is_bound_to_grant(self):
        with (
            self.relay() as archive,
            patch.object(api, "chat_grant", return_value=None),
            patch.object(
                api,
                "research_turn",
                return_value={
                    "role": "worker",
                    "operation": "o",
                    "attempt": "a",
                    "spec": {"methodology": "analist"},
                    "campaign": "c",
                    "cancel_reason": None,
                },
            ),
            patch("arc_lab.controller.agent_env.enabled", return_value=True),
            patch(
                "arc_lab.controller.agent_env.resolve",
                return_value={"PASS": "secret-value"},
            ),
        ):
            debug.tool(
                None,
                "a" * 64,
                {"name": "repository.read", "arguments": {"path": "fixture"}},
                {"text": "secret-value"},
            )
            for _ in range(100):
                if b"fixture" in archive.getvalue():
                    break
                time.sleep(0.01)
        self.assertNotIn(b"secret-value", archive.getvalue())
        row = json.loads(archive.getvalue().splitlines()[-1])
        self.assertEqual(row["role"], "analist")
        self.assertEqual(row["attempt"], "a")
        self.assertEqual(row["request"]["name"], "repository.read")

    def test_only_user_visible_summary_and_no_inline_image(self):
        self.assertEqual(
            debug.clean(
                {
                    "type": "reasoning",
                    "summary": ["Checking a failing test"],
                    "content": ["private"],
                    "encrypted_content": "private",
                }
            ),
            {"type": "summary", "summary": ["Checking a failing test"]},
        )
        self.assertEqual(
            debug.clean("data:image/png;base64,private"), "[inline image omitted]"
        )

    def test_codex_logs_and_filter(self):
        with contextlib.closing(sqlite3.connect(self.root / "logs_2.sqlite")) as db:
            db.execute(
                "create table logs(id integer,ts integer,ts_nanos integer,level text,target text,thread_id text,feedback_log_body text)"
            )
            db.executemany(
                "insert into logs values (?,1,2,'warn','transport','t',?)",
                [(1, "connection reset"), (2, "reasoning hidden")],
            )
            db.commit()
        batches = []

        def post(config, body, debug):
            batches.extend(body["batch"])
            return {"accepted": True}

        server = codex_server.Server()
        server.debug_home = self.root
        server.debug_last = {}
        with (
            patch.object(debug_client.client, "post", post),
            debug_client.recording(
                server, {"token": "hidden-key", "debug": "d"}, {"NAME": "hidden-secret"}
            ),
        ):
            server.recorder.record(
                "notification",
                {
                    "tokenUsage": {"total": {"inputTokens": 123}},
                    "auth": "hidden-login",
                    "item": {"type": "reasoning", "text": "hidden"},
                    "cookie": "hidden",
                    "content": "hidden-secret",
                    "raw": "hidden-key",
                },
            )
            debug_client.drain(
                server, io.BytesIO(b"hello\nAuthorization: Bearer hidden\n")
            )
            debug_client.logs(server)
        log = json.dumps(batches)
        self.assertNotIn("hidden", log)
        self.assertIn("inputTokens", log)
        self.assertIn("hello", log)
        self.assertEqual(log.count("connection reset"), 1)

    def test_archive_limits_and_prune(self):
        sink = io.BytesIO()
        archive = operator.Archive(sink, 512)
        archive.write({"test": "ok"})
        archive.write({"data": "x" * 900})
        self.assertTrue(archive.stop.is_set())
        self.assertIn(b"size_limit", sink.getvalue())
        old = self.root / ("arc-" + "a" * 32 + ".jsonl.gz")
        other = self.root / "other.jsonl.gz"
        for path in (old, other):
            path.touch()
            os.utime(path, (1, 1))
        operator.prune(self.root)
        self.assertFalse(old.exists())
        self.assertTrue(other.exists())

    def test_code_mode_calls_without_raw_messages_or_metadata(self):
        batches = []

        def post(config, body, debug):
            batches.extend(body["batch"])
            return {"accepted": True}

        server = codex_server.Server()
        server.deadline = time.monotonic() + 2
        frames = [
            {
                "method": "rawResponseItem/completed",
                "params": {"threadId": "t", "turnId": "v", "item": item},
            }
            for item in (
                {"type": "message", "content": "private"},
                {"type": "reasoning", "content": "private"},
                {
                    "type": "custom_tool_call",
                    "call_id": "c",
                    "name": "exec",
                    "input": "text(6*7)",
                    "metadata": "private",
                },
                {"type": "custom_tool_call_output", "call_id": "c", "output": "42"},
                {"type": "function_call", "name": "read", "arguments": "fixture"},
            )
        ]
        frames.append(
            {"method": "rawResponse/completed", "params": {"test": "private"}}
        )
        frames.append({"id": 1, "result": {"thread": {"id": "t"}}})
        server.buffer = b"".join(json.dumps(x).encode() + b"\n" for x in frames)
        with (
            patch.object(server, "_send") as send,
            patch.object(debug_client.client, "post", post),
            debug_client.recording(server, {"token": "grant", "debug": "r"}),
        ):
            server.start_thread()
            self.assertTrue(send.call_args.args[0]["params"]["experimentalRawEvents"])
        self.assertEqual(server.thread, "t")
        self.assertNotIn("private", json.dumps(batches))
        tools = [x["data"]["item"] for x in batches if x["kind"] == "tool"]
        self.assertEqual([t.get("call_id") for t in tools], ["c", "c", None])
        self.assertEqual(tools[0]["input"], "text(6*7)")
        self.assertEqual(tools[1]["output"], "42")
        self.assertEqual(tools[2]["arguments"], "fixture")
        with patch.object(server, "_rpc", return_value=frames[-1]["result"]) as rpc:
            server.start_thread()
            self.assertNotIn("experimentalRawEvents", rpc.call_args.kwargs)

    def test_persistent_chat_debug_starts_and_resumes(self):
        server = codex_server.Server()
        server.recorder = object()
        with patch.object(server, "_rpc", return_value={"thread": {"id": "t"}}) as rpc:
            server.start_thread(persistent=True)
            rpc.assert_called_once_with(
                "thread/start", ephemeral=False, approvalPolicy="never", experimentalRawEvents=True
            )
            rpc.reset_mock()
            server.start_thread(persistent=True, resume="t")
            rpc.assert_called_once_with(
                "thread/resume", threadId="t", excludeTurns=True, approvalPolicy="never"
            )
            with self.assertRaisesRegex(ValueError, "Unexpected resumed thread"):
                server.start_thread(resume="other")

    def test_existing_chat_log_is_not_backfilled(self):
        from unittest.mock import Mock

        server = codex_server.Server()
        server.recorder = Mock()
        server.debug_home = self.root
        server.debug_last = {}
        with contextlib.closing(sqlite3.connect(self.root / "logs_2.sqlite")) as db:
            db.execute("create table logs(id integer primary key,ts,ts_nanos,level,target,thread_id,feedback_log_body)")
            insert = "insert into logs(feedback_log_body) values (?)"
            db.execute(insert, ("earlier conversation",))
            db.commit()
            debug_client.logs(server, baseline=True)
            db.execute(insert, ("current conversation",))
            db.commit()
            debug_client.logs(server)
            debug_client.logs(server)
        server.recorder.record.assert_called_once()
        kind, row = server.recorder.record.call_args.args
        self.assertEqual(kind, "codex_log")
        self.assertEqual(row["feedback_log_body"], "current conversation")

    def test_interleaved_usage_and_no_login_exchange(self):
        a, b = os.pipe()
        config = {"token": "sensitive", "debug": "r"}
        stream = [
            {"id": 1, "result": {"accessToken": "private"}},
            {
                "method": "thread/tokenUsage/updated",
                "params": {
                    "threadId": "other",
                    "turnId": "x",
                    "tokenUsage": {"total": {"inputTokens": 80659}},
                },
            },
            {
                "method": "item/completed",
                "params": {
                    "threadId": "main",
                    "turnId": "y",
                    "item": {
                        "id": "42",
                        "type": "commandExecution",
                        "command": "printf test",
                        "aggregatedOutput": "test",
                    },
                },
            },
        ]
        batches = []

        def post(config, body, debug):
            batches.extend(body["batch"])
            return {"accepted": True}

        server = codex_server.Server()
        server.deadline = time.monotonic() + 1
        server.buffer = b"".join(json.dumps(x).encode() + b"\n" for x in stream)
        with (
            os.fdopen(a, "rb"),
            os.fdopen(b, "wb") as pipe,
            patch.object(debug_client.client, "post", post),
            debug_client.recording(server, config),
        ):
            server.process = type("Process", (), {"stdin": pipe})()
            server._send(
                {"method": "account/login/start", "params": {"token": "private"}}
            )
            server._send({"method": "turn/start", "params": {"input": "question"}})
            self.assertEqual([server._receive() for _ in stream], stream)
        contents = json.dumps(batches)
        for expected in (
            "question",
            "other",
            "80659",
            "printf test",
            "aggregatedOutput",
        ):
            self.assertIn(expected, contents)
        self.assertNotIn("private", contents)
