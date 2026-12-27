"""Offline B -> C -> repair. No live provider, real receipts or project files."""

import io
import json
import os
import tempfile
import time
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import replay
from boundaries import AppUsage, ResponsesFixture, Server, send_item
from growth import SPLIT
from runner.efficiency import workloads

from arc_lab.controller import session
from arc_lab.controller.codex_server import _charge
from arc_lab.controller.mcp import registry
from arc_lab.controller.research_steps import Steps

RISK = "Read-only results leave growth unresolved. Will the index fit in 256 MiB during sustained writes if the caller retains the original million-row list?"
PROTOCOL = (
    " Build a sorted million-row list. Run one million mixed operations at 30/40/30. "
    "Use new keys for every put and delete existing keys. Keep the original list alive. "
    "Sample peak memory every 50,000 operations. Verify all final values against expected results. "
    "Repeat in a clean process with the input released after construction. Compare both peaks with the limit."
)
REPAIR = (
    "The retained-input growth check was OOM-killed after 950,000 operations. "
    "Address the memory failure and preserve the other requirements."
)
MARKER = "B_ONLY_TOOL_OUTPUT_765"
SOURCES = (replay.source("B"), workloads.CONTROL, SPLIT)


def prompts():
    captures = {}

    def capture(req, stats, state):
        if req["role"] == "worker":
            captures[stats["stage"]] = deepcopy(req)

    with patch.object(replay, "measure", capture), redirect_stdout(io.StringIO()):
        replay.run("conditional")
    b, c = captures["B"], captures["C"]
    assert c["packet"]["snapshot"]["files"]["index.py"] == SOURCES[0]

    def render(extra):
        req = deepcopy(c)
        packet = req["packet"]
        plan = packet["plan"]
        (node,) = [
            n
            for n in packet["context"]["nodes"]
            if n["kind"] == "investigation" and n["id"] == plan["id"]
        ]
        assert plan["body"] == plan["reason"] == node["body"]
        plan["body"] = plan["reason"] = node["body"] = plan["body"] + " " + RISK + extra
        return session.prompt(req).decode()

    short, detailed = render(""), render(PROTOCOL)
    assert short.count(RISK) == 1 and detailed.replace(PROTOCOL, "") == short
    return session.prompt(b).decode(), short, detailed


def respond(self):
    req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    i = len(self.server.requests)
    self.server.requests.append(req)
    if i % 2 == 0:
        cmd = (
            "cat > index.py <<'EOF'\n"
            + SOURCES[i // 2]
            + "\nEOF\npython3 -B test_index.py"
        )
        if i == 0:
            cmd += " && printf B_ONLY_TOOL_ && printf OUTPUT_765"
        item = dict(
            id=f"fc_{i}",
            type="custom_tool_call",
            name="exec",
            call_id=f"write{i}",
            status="completed",
            input="text(await tools.exec_command({cmd:" + json.dumps(cmd) + "}))",
        )
    else:
        item = dict(
            id=f"msg_{i}",
            type="message",
            role="assistant",
            content=[
                dict(
                    type="output_text",
                    text="Updated index.py. Supplied tests passed. Independent evaluation pending.",
                )
            ],
        )
    send_item(self, i, item)


def run(root, b, c, resume, *, ephemeral=False, catalog=True, restore=False):
    case = AppUsage("test_warm_thread_receipts_are_deltas")
    try:
        case.setUp()
        requests = case.server.requests = []
        bridge = root / "bridge.py"
        bridge.write_text(
            f"import sys; sys.path.insert(0, {str(Path.cwd())!r})\n"
            "from arc_lab.controller.mcp.stdio import serve\n"
            "serve(sys.stdin.buffer, sys.stdout, 'worker', lambda body: {})\n"
        )
        args = (
            case.args
            + session.BASE[1 : session.BASE.index('web_search="disabled"') + 1]
            + [
                a.replace("/opt/arc/mcp_stdio.py", str(bridge))
                for a in registry.launcher("worker")
                if catalog
            ]
        )
        cwd = root / "work"
        cwd.mkdir(exist_ok=True)
        for k, v in workloads.files("B").items():
            (cwd / k).write_text(v)

        def start(client, thread=None):
            client.deadline = time.monotonic() + 60
            client.connect(args + ["app-server"], cwd=cwd, env=case.env)
            options = dict(
                cwd=str(cwd), approvalPolicy="never", sandbox="workspace-write"
            )
            if thread:
                response = client._rpc("thread/resume", threadId=thread, **options)
            else:
                response = client._rpc("thread/start", ephemeral=ephemeral, **options)
            client.thread = response["thread"]["id"]

        def turn(client, message, stage):
            client.steps = Steps(client.previous)
            reply = client._reply(message)
            trace = client.steps.finish(reply["usage"])
            assert reply["state"] == "finished" and len(requests) == 2 * (stage + 1)
            assert "OK" in str(
                [
                    x["output"]
                    for x in requests[-1]["input"]
                    if x.get("call_id") == f"write{2 * stage}" and "output" in x
                ]
            )
            assert (cwd / "index.py").read_text().strip() == SOURCES[stage].strip()
            return reply["usage"], trace["complete"]

        with Server() as client:
            start(client)
            usage, complete = turn(client, b, 0)
            assert complete
            thread, previous = client.thread, client.previous
        (cwd / "index.py").write_text(SOURCES[0])
        with Server() as client:
            start(client, thread if resume else None)
            assert (client.thread == thread) == resume
            if restore:
                client.previous = previous.copy()
            raw, complete = turn(client, c, 1)
            observed = client.previous
            corrected = _charge(previous if resume else {}, observed)
            assert corrected == usage and complete
            assert raw == {
                k: v * (2 if resume and not restore else 1) for k, v in usage.items()
            }
            assert turn(client, REPAIR, 2) == (usage, True)
        inputs = [session.encode(r["input"]) for r in requests]
        assert (MARKER.encode() in inputs[2]) == resume
        keys = [r.get("prompt_cache_key") for r in requests]
        assert all(keys) and (keys[0] == keys[2]) == resume
        cleaned = [
            session.encode(
                [{k: v for k, v in x.items() if k != "id"} for x in r["input"]]
            )
            for r in requests
        ]
        assert all(keys[i] == keys[2] for i in range(2, 6))
        assert all(
            r["input"][0]["tools"] == requests[0]["input"][0]["tools"] for r in requests
        )
        assert all(
            session.encode(r["input"]).count(RISK.encode()) == 1 for r in requests[2:]
        )
        return dict(
            resume=resume,
            ephemeral=ephemeral,
            catalog=catalog,
            restore=restore,
            prompt=len(c.encode()),
            inputs=list(map(len, inputs)),
            total=sum(map(len, inputs)),
            prefix=len(os.path.commonprefix([inputs[0], inputs[2]])),
            without_ids=len(os.path.commonprefix([cleaned[0], cleaned[2]])),
            setup=[len(session.encode(x)) for x in requests[0]["input"][:-1]],
            same_key=keys[0] == keys[2],
            observed_input=raw["input_tokens"],
            corrected_input=corrected["input_tokens"],
            complete=complete,
        )
    finally:
        case.doCleanups()


if __name__ == "__main__":
    if (
        not __debug__
        or os.getenv("ARC_TEST_POSTGRES") != "1"
        or not os.getenv("PGHOST", "").startswith("/")
    ):
        raise SystemExit(
            "Use disposable PostgreSQL on a local socket with assertions enabled"
        )
    b, short, detailed = prompts()
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(ResponsesFixture, "do_POST", respond),
    ):
        for resume in (False, True):
            for c in (short, detailed):
                print(json.dumps(run(Path(tmp).resolve(), b, c, resume)), flush=True)

        for options in (
            dict(resume=True, restore=True),
            dict(resume=False, ephemeral=True),
            dict(resume=False, ephemeral=True, catalog=False),
        ):
            print(json.dumps(run(Path(tmp).resolve(), b, short, **options)), flush=True)
