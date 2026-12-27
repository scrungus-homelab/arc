"""Operator-side dataset worker. No listener, shell commands or campaign-supplied code."""

import base64
import json
import os
import re
import select
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager

from arc_lab.controller import source_reader, tailnet

FAILURE = "Read failed. Check the peer, read-only credential, database and selected table or file. No data was attached."


def rpc(ns, base, action, **args):
    stack = "owner" if ns == "arc-controller" else ns.split("-")[1]
    msg = dict(action=action, base=base, stack=stack, **args)
    return json.loads(
        subprocess.check_output(
            [
                "kubectl",
                "-n",
                ns,
                "exec",
                "-i",
                "deploy/arc-controller",
                "-c",
                "controller",
                "--",
                "python3",
                "-B",
                "-m",
                "arc_lab.controller.data_bridge",
            ],
            input=json.dumps(msg).encode(),
            timeout=20,
            stderr=subprocess.DEVNULL,
        )
    )


def status(target):
    try:
        current = tailnet.host_status()
        peer = tailnet.resolve(current, target["host"], target["port"]).peer
        info = next(v for v in current["Peer"].values() if v["ID"] == peer)
        return {
            "BackendState": "Running",
            "Peer": {
                peer: {
                    k: info.get(k)
                    for k in ("ID", "InNetworkMap", "DNSName", "TailscaleIPs")
                }
            },
        }
    except (ValueError, PermissionError, subprocess.SubprocessError, OSError):
        return {}


def relay(listener, remote):
    """One libpq session over an already connected, device-bound Tailscale socket."""
    try:
        with listener.accept()[0] as local:
            local.settimeout(10)
            while True:
                ready, _, _ = select.select([local, remote], [], [], 40)
                if not ready:
                    return
                for src in ready:
                    data = src.recv(65536)
                    if not data:
                        return
                    (remote if src is local else local).sendall(data)
    except OSError:
        return


@contextmanager
def postgres(destination, password, plan):
    import psycopg

    with (
        tempfile.TemporaryDirectory() as folder,
        socket.socket(socket.AF_UNIX) as listener,
        tailnet.dial(destination) as remote,
    ):
        listener.bind(folder + "/.s.PGSQL.5432")
        listener.listen(1)
        listener.settimeout(6)
        thread = threading.Thread(target=relay, args=(listener, remote), daemon=True)
        thread.start()
        try:
            with psycopg.connect(
                host=folder,
                port=5432,
                dbname=plan["database"],
                user=plan["user"],
                password=password,
                connect_timeout=5,
                sslmode="disable",
                gssencmode="disable",
            ) as conn:
                yield conn
        finally:
            thread.join(timeout=1)


def export(job):
    dest = tailnet.Destination(**job["destination"])
    plan = job["plan"]
    values = job["credentials"]
    (key,) = values
    selection = plan["selection"]
    if plan["driver"] == "postgres":
        reader = source_reader.PostgreSQL(
            lambda d, v: postgres(d, v[key], plan), plan["schema"]
        )
        if not selection:
            tables = reader.inspect(dest, values)["tables"]
            if len(tables) != 1:
                names = [
                    n
                    for n in tables
                    if re.fullmatch("[A-Za-z_][A-Za-z_0-9]{0,62}", n)
                    and values[key] not in n
                ]
                return dict(
                    notice="Repeat the instruction with one readable table. Available tables include "
                    + (", ".join(names[:12]) or "none")
                    + "."
                )
            selection = next(iter(tables))
    elif plan["driver"] == "https":
        reader = source_reader.HTTPS(tailnet.https, key)
    else:
        raise ValueError
    buf = bytearray()
    for part in reader.export(dest, values, selection):
        if len(buf) + len(part) > source_reader.LIMIT:
            raise ValueError
        buf.extend(part)
    if not buf or values[key].encode() in buf:
        raise ValueError
    tailnet.recheck(tailnet.host_status(), dest)
    return dict(snapshot=base64.b64encode(buf).decode())


def process(ns, base):
    target = rpc(ns, base, "next")
    if not target:
        return
    job = rpc(ns, base, "claim", request=target["request"], status=status(target))
    if not job:
        return
    try:
        result = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "runner.environment.sources",
                    "read",
                ],
                input=json.dumps(job).encode(),
                env={"PATH": os.environ["PATH"], "HOME": "/nonexistent"},
                stderr=subprocess.DEVNULL,
                timeout=75,
            )
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        result = dict(notice=FAILURE)
    rpc(
        ns,
        base,
        "finish",
        status=status(target),
        result=dict(result, request=job["request"], claim=job["claim"]),
    )


def serve():
    from .service import targets

    while True:
        try:
            for ns, base in targets():
                try:
                    process(ns, base)
                except Exception:
                    print("Dataset worker unavailable", ns, file=sys.stderr)
        except Exception:
            print("Controller inventory unavailable", file=sys.stderr)
        time.sleep(10)


if __name__ == "__main__":
    if sys.argv[1:] == ["read"]:
        json.dump(export(json.load(sys.stdin)), sys.stdout)
    else:
        serve()
