"""Git smart HTTP for controllers. Personal access is read-only. App credentials stay here."""

import base64
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import ssl
import threading
import time

from .branches import eligible
from .github import Repository, operate
from .publication import github, sign

DISCOVER = "info/refs?service=git-upload-pack"
FETCH = "git-upload-pack"
WRITE_INFO = "info/refs?service=git-receive-pack"
PUSH = "git-receive-pack"
ROOT = Path("/git-tls")


def authorize(path, method, credential, routes, inventory, reserved, now):
    match = re.fullmatch(
        r"/(u[a-f0-9]{19})/([1-9][0-9]{0,18})/([a-z0-9-]+/[a-z0-9._-]+)[.]git/(.+)",
        path,
    )
    if not match:
        raise PermissionError()
    stack, number, name, operation = match.groups()
    if (
        (method, operation) not in (("GET", DISCOVER), ("POST", FETCH))
        or name in reserved
        or not 0 <= now - inventory["issued"] < 90
    ):
        raise PermissionError()
    bindings = eligible(routes, now)
    (route,) = [r for r in routes["Routes"] if r["ID"] == stack]
    binding = bindings[route["Subject"]]
    key = bytes.fromhex(route["GitRead"])
    scope = f"{stack}/{number}/{name}".encode()
    expected = "Bearer " + hmac.digest(key, scope, "sha256").hex()
    if len(key) != 32 or not hmac.compare_digest(expected, credential):
        raise PermissionError()
    entry = inventory["users"][binding.uid]
    (target,) = [
        Repository(**item)
        for item in entry["targets"].values()
        if str(item["repository"]) == number
    ]
    if (
        entry["state"] != "ready"
        or target.full_name.lower() != name
        or target.owner != binding.github
    ):
        raise PermissionError()
    return target, operation


def owner_target(path, method, credential, products, key):
    match = re.fullmatch(
        r"/owner/([1-9][0-9]{0,18})/([a-z0-9-]+/[a-z0-9._-]+)[.]git/(.+)", path
    )
    if not match:
        raise PermissionError()
    number, name, op = match.groups()
    (product,) = [
        p for p in products.values() if p["repository"] == name and p["id"] == number
    ]
    scope = f"owner/{number}/{name}".encode()
    expected = "Bearer " + hmac.digest(key, scope, "sha256").hex()
    if len(key) != 32 or not hmac.compare_digest(expected, credential):
        raise PermissionError()
    if (
        (method, op)
        not in (
            ("GET", DISCOVER),
            ("POST", FETCH),
            ("GET", WRITE_INFO),
            ("POST", PUSH),
            ("POST", "draft"),
        )
        or op == "draft"
        and not product.get("draft")
    ):
        raise PermissionError()
    return Repository(product["owner"], product["installation"], int(number), name), op


def check_push(body):
    # Exactly one non-deleting update. No tags, main, additional refs or push options.
    size = int(body[:4], 16)
    if size < 90 or body[size : size + 4] != b"0000":
        raise PermissionError()
    old, new, ref = body[4:size].split(b"\0", 1)[0].rstrip(b"\n").split(b" ")
    if (
        not re.fullmatch(b"[0-9a-f]{40}", old)
        or not re.fullmatch(b"[0-9a-f]{40}", new)
        or new == b"0" * 40
        or not (
            (ref == b"refs/heads/arc/research" and old != b"0" * 40)
            or (ref == b"refs/heads/arc/proposal-" + new and old == b"0" * 40)
        )
    ):
        raise PermissionError()


def draft(token, target, request):
    from urllib.parse import urlencode, parse_qs

    path = "/repos/" + target.full_name + "/pulls"
    if request.get("data") is None:
        query = parse_qs(request["query"].removeprefix("?"), strict_parsing=True)
        (head,) = query["head"]
        if not re.fullmatch(
            re.escape(target.full_name.split("/")[0]) + ":arc/proposal-[0-9a-f]{40}",
            head,
        ):
            raise ValueError()
        return github(
            "GET",
            path
            + "?"
            + urlencode(dict(state="all", base="main", head=head, per_page=2)),
            token,
        )
    data = request["data"]
    if (
        set(data) != {"base", "head", "draft", "title", "body"}
        or data["base"] != "main"
        or data["draft"] is not True
        or not re.fullmatch("arc/proposal-[0-9a-f]{40}", data["head"])
    ):
        raise ValueError()
    return github("POST", path, token, data)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 20

    def log_message(self, *args):
        pass

    def selection(self):
        (credential,) = self.headers.get_all("Authorization") or []
        if self.path.startswith("/owner/"):
            return owner_target(
                self.path,
                self.command,
                credential,
                json.loads(os.environ["ARC_OWNER_PROJECTS"]),
                bytes.fromhex(os.environ["ARC_OWNER_SCOPE"]),
            )
        return authorize(
            self.path,
            self.command,
            credential,
            json.loads(Path("/fleet/source.json").read_text()),
            json.loads(Path("/inventory/repositories.json").read_text()),
            json.loads(os.environ["ARC_RESERVED_REPOSITORIES"]),
            int(time.time()),
        )

    def handle_git(self):
        self.started = False
        try:
            target, operation = self.selection()
            lengths = self.headers.get_all("Content-Length") or ["0"]
            if len(lengths) != 1 or "Transfer-Encoding" in self.headers:
                raise ValueError()
            size = int(lengths[0])
            if not 0 <= size <= (32 << 20 if operation == PUSH else 1 << 20) or bool(
                size
            ) != (self.command == "POST"):
                raise ValueError()
            body = self.rfile.read(size) if size else None
            if size and len(body) != size:
                raise ValueError()
            if operation == PUSH:
                check_push(body)
            write = operation in (WRITE_INFO, PUSH)
            service = PUSH if write else FETCH
            app = self.server.app
            jwt = sign(app, Path("/signer/key.pem").read_bytes())

            def read(token, repo):
                if (
                    self.selection() != (target, operation)
                    or repo["owner"]["type"] != "User"
                ):
                    raise PermissionError()
                if operation == "draft":
                    raw = json.dumps(draft(token, target, json.loads(body))).encode()
                    self.started = True
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                headers = {
                    "Authorization": "Basic "
                    + base64.b64encode(("x-access-token:" + token).encode()).decode(),
                    "User-Agent": "git/arc",
                }
                if self.headers.get("Git-Protocol") == "version=2":
                    headers["Git-Protocol"] = "version=2"
                if operation == service:
                    headers["Content-Type"] = "application/x-" + service + "-request"
                conn = http.client.HTTPSConnection("github.com", timeout=20)
                try:
                    conn.request(
                        self.command,
                        "/" + target.full_name + ".git/" + operation,
                        body=body,
                        headers=headers,
                    )
                    response = conn.getresponse()
                    mime = (
                        "application/x-"
                        + service
                        + "-"
                        + ("result" if operation == service else "advertisement")
                    )
                    if (
                        response.status != 200
                        or response.getheader("Content-Type") != mime
                    ):
                        raise ValueError("GitHub rejected read")
                    self.started = True
                    self.send_response(200)
                    self.send_header("Content-Type", mime)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Transfer-Encoding", "chunked")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    remaining = 256 << 20
                    while part := response.read(65536):
                        remaining -= len(part)
                        if remaining < 0:
                            raise ValueError("oversize pack")
                        self.wfile.write(b"%x\r\n" % len(part) + part + b"\r\n")
                    self.wfile.write(b"0\r\n\r\n")
                finally:
                    conn.close()

            operate(
                github,
                jwt,
                app,
                target,
                "branch" if write else "draft" if operation == "draft" else "read",
                read,
            )
        except Exception as exc:
            print("Git read refused", type(exc).__name__, flush=True)
            if not self.started:
                self.send_error(403)

    do_GET = do_POST = handle_git


class Service(ThreadingHTTPServer):
    slots = threading.BoundedSemaphore(8)

    def process_request(self, request, address):
        if not self.slots.acquire(False):
            request.close()
            return
        super().process_request(request, address)

    def process_request_thread(self, request, address):
        try:
            request.settimeout(10)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(ROOT / "tls.crt", ROOT / "tls.key")
            with ctx.wrap_socket(request, server_side=True) as sock:
                self.finish_request(sock, address)
                sock.settimeout(1)
                sock.unwrap().close()
        except OSError:
            pass
        finally:
            request.close()
            self.slots.release()


def start(app):
    if ROOT.exists():
        server = Service(("0.0.0.0", 9443), Handler)
        server.app = app
        threading.Thread(target=server.serve_forever, daemon=True).start()
