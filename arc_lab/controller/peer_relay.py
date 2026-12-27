"""One private reverse channel per host executor. No public listener or durable payload."""

import os
import select
import socket
import sys
import tempfile
import time
from pathlib import Path


def relay():
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="arc-peer-", dir="/tmp") as directory:
        with socket.socket(socket.AF_UNIX) as server:
            server.bind(directory + "/shell")
            server.listen(1)
            if server not in select.select([server, sys.stdin], [], [], 120)[0]:
                return
            client, _ = server.accept()
        with client:
            end = time.monotonic() + 38
            while time.monotonic() < end:
                ready, _, _ = select.select([client, sys.stdin], [], [], 2)
                for source in ready:
                    data = os.read(source.fileno(), 65536)
                    if not data:
                        return
                    if source is client:
                        sys.stdout.buffer.write(data)
                        sys.stdout.buffer.flush()
                    else:
                        client.sendall(data)


def exchange(packet, authorized):
    import json

    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        for path in Path("/tmp").glob("arc-peer-*/shell"):
            with socket.socket(socket.AF_UNIX) as sock:
                sock.settimeout(2)
                try:
                    sock.connect(str(path))
                except OSError:
                    continue
                if not authorized():
                    return dict(error="Turn inactive")
                message = json.dumps(packet).encode() + b"\n"
                if len(message) > 6 << 20:
                    raise ValueError("command too large")
                sock.sendall(message)
                result = bytearray()
                until = time.monotonic() + 32
                limit = (
                    (6 << 20)
                    if packet.get("purpose") in ("prepare", "product")
                    else 131072
                )
                check = time.monotonic() + 0.5
                while time.monotonic() < until and len(result) < limit:
                    if select.select([sock], [], [], 0.6)[0]:
                        chunk = sock.recv(65536)
                        if not chunk:
                            break
                        result.extend(chunk)
                        if b"\n" in chunk:
                            return json.loads(result)
                    if time.monotonic() >= check:
                        if not authorized():
                            return dict(error="Campaign access changed")
                        check = time.monotonic() + 0.5
                return dict(
                    error="Command interrupted. Verify effects before retrying."
                )
        time.sleep(0.2)
    return dict(error="Campaign shell unavailable or busy. No command started.")


if __name__ == "__main__":
    relay()
