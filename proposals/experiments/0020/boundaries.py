"""Local synthetic Responses server. Run with ARC tests in PYTHONPATH."""

import json
import re
import sys
import time
from unittest.mock import patch

from test_app_usage import AppUsage, ResponsesFixture, Server


def respond(self):
    req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    i = self.server.n
    self.server.n += 1
    item = {
        "id": "msg",
        "type": "message",
        "role": "assistant",
        "content": [{"type": "output_text", "text": "ok"}],
    }
    if i == 0:
        item = {
            "id": "fc_1",
            "type": "custom_tool_call",
            "name": "exec",
            "call_id": "synthetic",
            "input": "text(await tools.exec_command({cmd:'sleep 2 && printf fixture',yield_time_ms:250}))",
            "status": "completed",
        }
    if i == 1:
        match = re.search(r"session_id[^0-9]{1,6}([0-9]+)", json.dumps(req))
        self.server.session_seen = bool(match)
        if match:
            item = {
                "id": "fc_2",
                "type": "custom_tool_call",
                "name": "exec",
                "call_id": "poll",
                "input": "text(await tools.write_stdin({session_id:"
                + match[1]
                + ",chars:'',yield_time_ms:3000}))",
                "status": "completed",
            }
    if i == 2:
        self.server.poll_finished = any(
            "fixture" in str(x.get("output", ""))
            for x in req.get("input", [])
            if x.get("call_id") == "poll"
        )
        item = {
            "id": "fc_3",
            "type": "custom_tool_call",
            "name": "exec",
            "call_id": "compute",
            "input": "text(6*7)",
            "status": "completed",
        }
    if i == 3:
        self.server.calculated = any(
            "42" in str(x.get("output", ""))
            for x in req.get("input", [])
            if x.get("call_id") == "compute"
        )
    send_item(self, i, item)


def send_item(self, i, item):
    usage = {
        "input_tokens": 37,
        "output_tokens": 11,
        "total_tokens": 48,
        "input_tokens_details": {"cached_tokens": 9},
        "output_tokens_details": {"reasoning_tokens": 4},
    }
    events = [
        {"type": "response.created", "response": {"id": f"resp{i}"}},
        {"type": "response.output_item.done", "output_index": 0, "item": item},
        {
            "type": "response.completed",
            "response": {
                "id": f"resp{i}",
                "status": "completed",
                "output": [item],
                "usage": usage,
            },
        },
    ]
    body = "".join(f"data: {json.dumps(e)}\n\n" for e in events).encode()
    self.send_response(200)
    self.send_header("Content-Type", "text/event-stream")
    self.send_header("Content-Length", str(len(body)))
    self.end_headers()
    self.wfile.write(body)


def run():
    turns = []
    active = set()
    marks = []

    def monitor(*event):
        if len(event) < 3:
            return
        _, method, params = event
        if method in ("item/started", "item/completed"):
            item = params["item"]
            if item["type"] == "commandExecution":
                if method == "item/started":
                    active.add(item["id"])
                    marks.append("start")
                else:
                    assert item["id"] in active and item["exitCode"] == 0
                    active.remove(item["id"])
                    marks.append("finish")
            if item["type"] == "agentMessage" and method == "item/completed":
                marks.append("message")
        if method == "thread/tokenUsage/updated":
            usage = params["tokenUsage"]["total"]
            turns.append(
                (tuple(marks), len(active), usage["inputTokens"], usage["outputTokens"])
            )
            marks.clear()

    case = AppUsage("test_warm_thread_receipts_are_deltas")
    try:
        case.setUp()
        case.server.n = 0
        with Server() as server, patch.object(ResponsesFixture, "do_POST", respond):
            server.deadline = time.monotonic() + 24
            server.connect(case.args + ["app-server"], cwd=case.home, env=case.env)
            server.start_thread()
            server.monitor = monitor
            if "--candidate" in sys.argv:
                from arc_lab.controller.research_steps import Steps

                server.steps = Steps(server.previous)
            usage = server._reply("Run the fixture.")["usage"]
            if "--candidate" in sys.argv:
                trace = server.steps.finish(usage)
                assert trace["complete"], trace
                assert [s["open_commands"] for s in trace["steps"]] == [1, 0, 0, 0]
                assert all(s["tokens"] == [37, 11, 9, 4] for s in trace["steps"])
                assert trace["total"] == [148, 44, 36, 16]
        assert (
            case.server.session_seen
            and case.server.poll_finished
            and case.server.calculated
        )
        assert usage == {
            "input_tokens": 148,
            "output_tokens": 44,
            "cached_input_tokens": 36,
            "reasoning_output_tokens": 16,
        }
        print(turns)
        assert turns == [
            (("start",), 1, 37, 11),
            (("finish",), 0, 74, 22),
            ((), 0, 111, 33),
            (("message",), 0, 148, 44),
        ]
    finally:
        case.doCleanups()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    run()
