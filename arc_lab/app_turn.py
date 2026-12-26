"""One App Server turn for an operator-controlled launcher with its own profile."""

import json
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

from .controller.codex_server import Server, terminal_events


def run(
    argv,
    message,
    timeout,
    *,
    schema=None,
    cwd=None,
    env=None,
    model=None,
    stderr=subprocess.DEVNULL,
    no_tools=False,
):
    activity = deque(maxlen=256)

    def observe(method, item):
        kind = item.get("type")
        name = {
            "fileChange": "file_change",
            "commandExecution": "command_execution",
            "mcpToolCall": "mcp_tool_call",
        }.get(kind)
        if not name:
            return
        data = dict(type=name, status=item.get("status"))
        if kind == "fileChange":
            data["changes"] = [
                dict(path=c.get("path")) for c in item.get("changes", [])
            ]
        activity.append(dict(type=method.replace("/", "."), item=data))

    with Server() as server:
        server.deadline = time.monotonic() + timeout
        server.observe = observe
        server.connect(
            [*argv, "app-server", *(["--no-tools"] if no_tools else [])],
            cwd=cwd,
            env=env,
            stderr=stderr,
        )
        server.start_thread(**({"model": model} if model else {}))
        reply = server._reply(message, schema=schema)
        events, code = terminal_events(reply, activity)
        # Let a container launcher exit before collecting its writable snapshot.
        # Even a bad exit after a verified terminal event must settle the charge.
        try:
            server.process.stdin.close()
            if server.process.wait(
                timeout=max(0, min(5, server.deadline - time.monotonic()))
            ):
                code = 1
        except (OSError, subprocess.TimeoutExpired):
            code = 1
        return events, code


def main(args):
    # The wrapper validates model and effort before constructing the fixed launcher.
    timeout, schema, model, *argv = args
    events, code = run(
        argv,
        sys.stdin.read(),
        int(timeout),
        schema=json.loads(Path(schema).read_text()) if schema else None,
        model=model,
        stderr=sys.stderr,
    )
    for event in events:
        print(json.dumps(event))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
