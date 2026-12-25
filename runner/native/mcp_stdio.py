"""Started by Codex outside the model's filesystem and network sandbox."""

import json
import sys
from pathlib import Path

sys.path.insert(0, "/opt/arc")
from arc_lab.controller.mcp import client, stdio

if __name__ == "__main__":
    if sys.argv[1:] == ["chat"]:

        def config():
            return json.loads(Path("/tmp/arc-chat/config.json").read_bytes())

        stdio.serve(
            sys.stdin.buffer,
            sys.stdout,
            config()["profile"],
            lambda body: client.chat_read(config(), body),
        )
        sys.exit(0)
    request = json.loads(Path("/input/tree/request.json").read_bytes())
    stdio.serve(
        sys.stdin.buffer,
        sys.stdout,
        request["mcp"].get("profile", request["role"]),
        lambda body: client.post(request["mcp"], body),
    )
