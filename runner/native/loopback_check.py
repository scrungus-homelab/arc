"""Offline check for the subscription image. Run in a disposable container."""

import socket
import subprocess
from pathlib import Path
from unittest.mock import patch

from arc_lab.controller import session

CHECK = r"""
import errno, os, socket, sys
from urllib.parse import urlsplit

assert {line.split(":")[0].strip() for line in open("/proc/net/dev") if ":" in line} == {"lo"}
with socket.socket() as client:
    client.settimeout(2)
    assert client.connect_ex(("127.0.0.1", int(sys.argv[1]))) == errno.ECONNREFUSED
with socket.socket() as client:
    client.settimeout(2)
    assert client.connect_ex(("192.0.2.1", 443)) == errno.ENETUNREACH
with socket.socket() as server:
    server.bind(("127.0.0.1", 0))
    server.listen()
    server.settimeout(2)
    with socket.create_connection(server.getsockname(), 2) as client, server.accept()[0] as peer:
        peer.sendall(b"preview")
        assert client.recv(7) == b"preview"

proxy = urlsplit(os.environ["HTTPS_PROXY"])
for host in ("127.0.0.1", "arc-provider", "192.0.2.1", "unapproved.invalid"):
    with socket.create_connection((proxy.hostname, proxy.port), 3) as client:
        client.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n".encode())
        assert client.makefile("rb").readline().startswith(b"HTTP/1.1 403 ")
"""


def main():
    Path(session.PROFILE).mkdir(mode=0o700)
    with patch.object(session.subscription, "inspect", return_value="session_detected"):
        session.preflight()
    with socket.socket() as outer:
        outer.bind(("127.0.0.1", 0))
        outer.listen()
        for values, hosts in (
            ({}, []),
            ({"HTTPS_PROXY": "http://127.0.0.1:1"}, ["allowed.example"]),
        ):
            subprocess.run(
                session.BASE
                + session.environment_args(values, hosts)
                + [
                    "sandbox", "-P", "arc", "--",
                    "python3", "-I", "-c", CHECK, str(outer.getsockname()[1]),
                ],
                env=dict(session.ENV, **values),
                cwd=session.WORK,
                check=True,
                timeout=30,
            )
    print("Private loopback and proxy isolation passed")


if __name__ == "__main__":
    main()
