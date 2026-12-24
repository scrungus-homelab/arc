"""Read the selected personal repository through the trusted App, never return credentials."""
import json
import os
from pathlib import Path
import re
import socketserver
import threading
import time
from urllib.parse import quote

from .github import Repository, operate
from .publication import github, sign


def inspect_selection(request, snapshot, load, app, jwt, api=github):
    uid = request["subject"]
    binding = load()[uid]
    name = request["repository"]
    if (not 0 <= time.time() - snapshot["issued"] < 90 or
            binding.stack != request["stack"] or not binding.active):
        raise PermissionError("stale identity")
    entry = snapshot["users"][uid]
    target = Repository(**entry["targets"][name])
    reserved = json.loads(os.getenv("ARC_RESERVED_REPOSITORIES", "[]"))
    if (entry["state"] != "ready" or target.full_name != name or
            target.owner != binding.github or name.lower() in reserved or
            str(target.repository) != request["id"]):
        raise PermissionError("invalid repository")

    def read(token, repo):
        base = "/repos/" + name + "/branches"
        branch = repo["default_branch"]
        sha = ""
        if api("GET", base + "?per_page=1", token):
            sha = api("GET", base + "/" + quote(branch, safe=""), token)["commit"]["sha"]
            if not re.fullmatch("[a-f0-9]{40}", sha):
                raise ValueError("invalid branch")
        return dict(repository=name, id=str(target.repository), owner=str(target.owner),
                    installation=str(target.installation), head=sha)

    result = operate(api, jwt, app, target, "read", read)
    if load().get(uid) != binding:
        raise PermissionError("identity changed")
    return result


def start(directory, load, app, refresh):
    path = directory / "selection.sock"
    path.unlink(missing_ok=True)

    class Selection(socketserver.StreamRequestHandler):
        timeout = 3
        def handle(self):
            try:
                request = json.loads(self.rfile.readline(2048))
                if request.get("action") == "refresh":
                    if refresh(request["subject"],request["stack"]):
                        self.wfile.write(b'{"refreshed":true}\n')
                    else:
                        self.wfile.write(b'{}\n')
                    return
                snapshot = json.loads((directory / "repositories.json").read_text())
                jwt = sign(app, Path("/signer/key.pem").read_bytes())
                reply = inspect_selection(request, snapshot, load, app, jwt)
            except Exception as exc:
                print("Repository selection unavailable", type(exc).__name__, flush=True)
                reply = {}
            self.wfile.write(json.dumps(reply).encode() + b"\n")

    server = socketserver.UnixStreamServer(str(path), Selection)
    threading.Thread(target=server.serve_forever, daemon=True).start()
