"""Offline 0009 probe. Real Codex clients, fake loopback Responses, no login."""

import io
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path

from test_app_usage import ResponsesFixture

from arc_lab.app_turn import run
from arc_lab.token_usage import exec_receipt


class HeldResponses(ResponsesFixture):
    def do_POST(self):
        data = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append(data)
        if b"hold-research-009" in data or b"hold-chat-009" in data:
            event = (
                self.server.chat if b"hold-chat-009" in data else self.server.research
            )
            event.set()
            if not self.server.release.wait(75):
                return
        self.rfile = io.BytesIO(data)
        try:
            super().do_POST()
        except (BrokenPipeError, ConnectionResetError):
            pass


@unittest.skipUnless(shutil.which("codex"), "Codex CLI unavailable")
class Overlap(unittest.TestCase):
    def launch(self, home, *, research=False):
        home.mkdir(exist_ok=True)
        args = [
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
        env = dict(PATH=os.environ["PATH"], HOME=str(home), CODEX_HOME=str(home))
        if research:
            pool = self.enterContext(ThreadPoolExecutor(max_workers=1))
            self.addCleanup(self.server.release.set)
            return pool.submit(run, args, "hold-research-009", 75, cwd=home, env=env)
        proc = self.enterContext(
            subprocess.Popen(
                args + ["app-server"],
                cwd=home,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        )
        self.addCleanup(proc.kill)
        return proc

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = self.server = self.enterContext(
            ThreadingHTTPServer(("127.0.0.1", 0), HeldResponses)
        )
        server.research = threading.Event()
        server.chat = threading.Event()
        server.release = threading.Event()
        server.requests = []
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.release.set)

    def test_chat_while_research_runs(self):
        self.overlap(shared=False)

    def test_shared_empty_home(self):
        # No auth files. This does not establish safe concurrent token renewal.
        self.overlap(shared=True)

    def overlap(self, shared):
        home = self.root / "research"
        research = self.launch(home, research=True)
        self.assertTrue(self.server.research.wait(25))
        chat = self.launch(home if shared else self.root / "chat")
        events = queue.Queue()

        def reader():
            for line in chat.stdout:
                events.put(json.loads(line))
            events.put(None)

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()

        def send(**msg):
            chat.stdin.write(json.dumps(msg).encode() + b"\n")
            chat.stdin.flush()

        def wait(field, value):
            for _ in range(200):
                event = events.get(timeout=20)
                self.assertIsNotNone(event, "chat exited")
                if event.get(field) == value:
                    self.assertNotIn("error", event)
                    return event
            self.fail("event limit reached")

        send(
            id=1,
            method="initialize",
            params=dict(clientInfo=dict(name="arc", version="1")),
        )
        wait("id", 1)
        send(method="initialized")
        send(
            id=2,
            method="thread/start",
            params=dict(modelProvider="fixture", approvalPolicy="never"),
        )
        tid = wait("id", 2)["result"]["thread"]["id"]
        for number, text in enumerate(
            ("first-chat-009", "followup-009", "hold-chat-009"), 3
        ):
            send(
                id=number,
                method="turn/start",
                params=dict(threadId=tid, input=[dict(type="text", text=text)]),
            )
            turn = wait("id", number)["result"]["turn"]["id"]
            if number == 5:
                break
            done = wait("method", "turn/completed")["params"]
            self.assertEqual(done["threadId"], tid)
            self.assertEqual(done["turn"]["id"], turn)
            self.assertEqual(done["turn"]["status"], "completed")
            self.assertFalse(research.done())
        self.assertTrue(self.server.chat.wait(20))
        chat.kill()
        chat.wait(timeout=5)
        thread.join(timeout=5)
        self.assertFalse(research.done())
        self.server.release.set()
        events, code = research.result(timeout=12)
        self.assertEqual(code, 0)
        receipt = exec_receipt(events)
        self.assertNotEqual(receipt["thread"], tid)
        self.assertEqual(receipt["usage"]["input_tokens"], 37)
        self.assertEqual(receipt["usage"]["output_tokens"], 11)
        self.assertEqual(len(self.server.requests), 4)
        self.assertIn(b"first-chat-009", self.server.requests[2])
        self.assertNotIn(b"hold-research-009", b"".join(self.server.requests[1:]))
