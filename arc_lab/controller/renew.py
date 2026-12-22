"""Subscription runtime only. No login, logout, inference or caller-supplied RPC."""

import fcntl
import json
import os
import re
import select
import subprocess
import time
from pathlib import Path

from . import session, subscription


def account(process):
    deadline = time.monotonic() + 35
    buf = b""

    def send(**message):
        process.stdin.write(session.encode(message) + b"\n")
        process.stdin.flush()

    def receive(number):
        nonlocal buf
        for _ in range(100):
            while b"\n" not in buf:
                wait = deadline - time.monotonic()
                if wait <= 0 or not select.select([process.stdout], [], [], wait)[0]:
                    raise TimeoutError
                chunk = os.read(process.stdout.fileno(), 16384)
                if not chunk or len(buf) > 1048576:
                    raise ValueError
                buf += chunk
            line, buf = buf.split(b"\n", 1)
            item = json.loads(line)
            if item.get("id") == number:
                return item["result"]
        raise ValueError

    send(
        id=1, method="initialize", params=dict(clientInfo=dict(name="arc", version="1"))
    )
    receive(1)
    send(method="initialized")
    send(id=2, method="account/read", params=dict(refreshToken=True))
    info = receive(2)["account"]
    if info is None:
        return "login_required"
    return "account_detected" if info.get("type") == "chatgpt" else "unavailable"


def run(key):
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError
    root = session.PROFILE.parent / "turns"
    root.mkdir(mode=0o700, exist_ok=True)
    with (root / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (root / "pending").exists():
            return "blocked"
        status = subscription.inspect(session.CLI, session.PROFILE)
        if status == "login_required":
            return status
        if status != "session_detected":
            return "unavailable"
        Path(session.ENV["TMPDIR"]).mkdir(mode=0o700, exist_ok=True)
        # A replacement Pod cannot repeat even a partially completed refresh.
        (root / ("renew-" + key)).touch(mode=0o600, exist_ok=False)
        session.sync_directory(root)
        with subprocess.Popen(
            [str(session.CLI), "-c", 'forced_login_method="chatgpt"', "app-server"],
            cwd=session.ENV["TMPDIR"],
            env=session.ENV,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as process:
            try:
                return account(process)
            finally:
                process.terminate()
                try:
                    process.wait(3)
                except subprocess.TimeoutExpired:
                    process.kill()


def report(key):
    try:
        status = run(key)
    except Exception:
        status = "unavailable"
    return session.encode(dict(binding=key, status=status))
