"""Exercise the real CLI against a loopback Responses fixture with no login."""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from arc_lab import app_turn
from arc_lab.controller.codex_server import Server
from arc_lab.token_usage import exec_receipt


class ResponsesFixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.server.last_body = self.rfile.read(int(self.headers["Content-Length"]))
        if getattr(self.server, "interrupt_once", False):
            self.server.interrupt_once = False
            body = b'data: {"type":"response.created","response":{"id":"partial"}}\n\n'
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        item = dict(
            id="msg",
            type="message",
            role="assistant",
            content=[dict(type="output_text", text="ok")],
        )
        usage = dict(
            input_tokens=37,
            output_tokens=11,
            total_tokens=48,
            input_tokens_details=dict(cached_tokens=9),
            output_tokens_details=dict(reasoning_tokens=4),
        )
        events = [
            dict(type="response.created", response=dict(id="resp")),
            dict(type="response.output_item.done", output_index=0, item=item),
            dict(
                type="response.completed",
                response=dict(
                    id="resp", status="completed", output=[item], usage=usage
                ),
            ),
        ]
        body = "".join(f"data: {json.dumps(e)}\n\n" for e in events).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@unittest.skipUnless(shutil.which("codex"), "Codex CLI unavailable")
class AppUsage(unittest.TestCase):
    def setUp(self):
        self.server = self.enterContext(HTTPServer(("127.0.0.1", 0), ResponsesFixture))
        self.home = self.enterContext(tempfile.TemporaryDirectory())
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.args = [
            "codex",
            "-c",
            'model_provider="fixture"',
            "-c",
            'model_providers.fixture.name="fixture"',
            "-c",
            f'model_providers.fixture.base_url="http://127.0.0.1:{self.server.server_port}/v1"',
            "-c",
            'model_providers.fixture.wire_api="responses"',
        ]
        self.env = dict(PATH=os.environ["PATH"], HOME=self.home, CODEX_HOME=self.home)

    def test_recovered_stream_settles_once(self):
        import contextlib
        import sqlite3

        from arc_lab import token_usage
        from arc_lab.codex_inference import usage

        self.server.interrupt_once = True
        events, code = app_turn.run(
            self.args, "Reply ok", 40, cwd=self.home, env=self.env
        )
        self.assertEqual(code, 0)
        self.assertFalse(self.server.interrupt_once)
        receipt = usage(events, successful_exit=True)
        self.assertEqual(receipt.counters["input_tokens"], 37)
        with contextlib.closing(sqlite3.connect(":memory:")) as db:
            token_usage.initialize(db)
            token_usage.reserve(db, "fixture-op", 48)
            for _ in range(2):
                self.assertTrue(
                    token_usage.observe(
                        db, "fixture-op", receipt.receipt_id, receipt.counters
                    )
                )
            self.assertEqual(
                token_usage.summary(db), dict(known_tokens=48, unknown_attempts=0)
            )
        historical = (
            events[:2] + [dict(type="error", message="reconnecting")] + events[2:]
        )
        self.assertFalse(exec_receipt(historical))
        self.assertTrue(exec_receipt(historical, successful_exit=True))
        for bad in (
            events[:-1],
            events + [{"type": "error", "message": "late"}],
            events[:-1] + [{"type": "turn.failed"}, events[-1]],
            events + [dict(events[-1], usage={"input_tokens": 1})],
        ):
            self.assertFalse(exec_receipt(bad, successful_exit=True))
        self.assertIsNone(
            usage(
                events[:-1] + [{"type": "turn.completed"}], successful_exit=True
            ).counters
        )

    def test_debug_records_visible_turn_without_altering_the_receipt(self):
        from unittest.mock import patch
        from arc_lab.controller import debug_client

        batches = []

        def upload(config, body, *, debug):
            self.assertTrue(debug)
            batches.extend(body["batch"])
            return {"accepted": True}

        client = Server()
        config = {"debug": "fixture", "token": "private-grant"}
        with (
            patch.object(debug_client.client, "post", side_effect=upload),
            debug_client.recording(client, config),
            client,
        ):
            client.deadline = time.monotonic() + 30
            client.connect(self.args + ["app-server"], cwd=self.home, env=self.env)
            client.start_thread()
            reply = client._reply("Debug the fixture")
        self.assertEqual(reply["usage"]["input_tokens"], 37)
        self.assertEqual(reply["usage"]["output_tokens"], 11)
        self.assertEqual([row["seq"] for row in batches], list(range(1, len(batches)+1)))
        self.assertEqual(batches[-1]["kind"], "end")
        marks = {row["kind"]: row["data"] for row in batches}
        self.assertEqual(marks["boundary"]["threadId"], reply["thread"])
        self.assertEqual(marks["boundary"]["turnId"], reply["turn"])
        self.assertEqual(marks["receipt"], reply["usage"])
        captured = json.dumps(batches)
        for item in ("Debug the fixture", "agentMessage", "thread/tokenUsage/updated", reply["thread"], reply["turn"]):
            self.assertIn(item, captured)
        self.assertNotIn(config["token"], captured)

    def test_warm_thread_receipts_are_deltas(self):
        with Server() as client:
            client.deadline = time.monotonic() + 60
            client.connect(self.args + ["app-server"], cwd=self.home, env=self.env)
            client.start_thread()
            from arc_lab.controller.research_steps import Steps

            first = client._reply("Reply ok")
            client.steps = Steps(client.previous)
            second = client._reply("Again")
            trace = client.steps.finish(second["usage"])
            self.assertTrue(trace["complete"])
            self.assertEqual(trace["total"], [37, 11, 9, 4])
            self.assertEqual(first["thread"], second["thread"])
            self.assertNotEqual(first["turn"], second["turn"])
            self.assertEqual(first["usage"], second["usage"])
            self.assertEqual(
                second["usage"],
                dict(
                    input_tokens=37,
                    output_tokens=11,
                    cached_input_tokens=9,
                    reasoning_output_tokens=4,
                ),
            )
            self.assertEqual(client.previous["inputTokens"], 74)
