"""One-role volume transfer. The trusted helper never sees a Kubernetes token."""

import base64
import json
import socket
import ssl
import sys
from pathlib import Path

from . import mounted
from . import workspace as ws

ROOT = Path("/volume")
CERTS = Path("/transfer-tls")
MAX_WIRE = 52 << 20


def context(server):
    purpose = ssl.Purpose.CLIENT_AUTH if server else ssl.Purpose.SERVER_AUTH
    ctx = ssl.create_default_context(purpose, cafile=str(CERTS / "ca.crt"))
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_cert_chain(CERTS / "tls.crt", CERTS / "tls.key")
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    return ctx


def send(conn, data):
    ws.require(len(data) <= MAX_WIRE)
    conn.sendall(len(data).to_bytes(4, "big") + data)


def receive(conn):
    with conn.makefile("rb") as f:
        header = f.read(4)
        ws.require(len(header) == 4)
        size = int.from_bytes(header, "big")
        ws.require(size <= MAX_WIRE)
        data = f.read(size)
        ws.require(len(data) == size)
        return data


def exchange(ip, action, workspace, key, payload):
    ctx = context(False)
    with socket.create_connection((ip, 8443), timeout=10) as sock:
        with ctx.wrap_socket(sock, server_hostname="arc-transfer") as conn:
            marker = ws.encode([action, workspace, key])
            ws.require(receive(conn) == marker)
            send(conn, payload)
            return receive(conn)


def packet(raw, files):
    return ws.encode(
        dict(
            manifest=json.loads(raw),
            files={k: base64.b64encode(v).decode() for k, v in files.items()},
        )
    )


def prepare(payload, workspace, key):
    message = json.loads(payload)
    raw = ws.encode(message["manifest"])
    meta = ws.open_manifest(raw, key)
    ws.require(meta["workspace"] == workspace and meta["limit"] <= mounted.MAX_INPUT)
    files = message["files"]
    ws.require(set(files) == {e["path"] for e in meta["files"]})
    tree = ROOT / "tree"
    tree.mkdir()
    for entry in meta["files"]:
        name = entry["path"]
        data = base64.b64decode(files[name], validate=True)
        ws.require(len(data) == entry["size"] and ws.digest(data) == entry["sha256"])
        path = tree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
    ws.verify(tree, raw, key)
    with (ROOT / "manifest").open("xb") as f:
        f.write(raw)


def serve(action, workspace, key):
    ws.require(action in ("prepare", "collect") and ws.identifier(workspace))
    ctx = context(True)
    with socket.create_server(("0.0.0.0", 8443)) as listener:
        while True:
            sock, _ = listener.accept()
            with sock:
                sock.settimeout(15)
                try:
                    with ctx.wrap_socket(sock, server_side=True) as conn:
                        ws.require(
                            ("DNS", "arc-scheduler")
                            in conn.getpeercert()["subjectAltName"]
                        )
                        send(conn, ws.encode([action, workspace, key]))
                        payload = receive(conn)
                        if action == "prepare":
                            prepare(payload, workspace, key)
                            try:
                                send(conn, b"prepared")
                            except OSError:
                                pass
                            return
                        if payload == b"stored":
                            send(conn, b"done")
                            return
                        ws.require(payload == b"collect")
                        send(
                            conn,
                            ws.collect(ROOT, {"result": mounted.MAX_OUTPUT})["result"],
                        )
                except (ssl.SSLError, ConnectionError, TimeoutError):
                    continue


if __name__ == "__main__":
    try:
        serve(*sys.argv[1:])
    except Exception:
        sys.exit(1)
