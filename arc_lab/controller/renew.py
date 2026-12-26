"""Subscription runtime only. No login, logout, inference or caller-supplied RPC."""

import fcntl
import json
import os
import re
import select
import subprocess
import time
from pathlib import Path

from ..role_profiles import EFFORTS
from . import session, subscription


def _read(process, *, quota=False, catalog=False):
    deadline = time.monotonic() + (5 if quota else 35)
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
    if catalog:
        models, efforts = {}, {}
        params = {"includeHidden": False}
        for number in range(2, 22):
            send(id=number, method="model/list", params=params)
            page = receive(number)
            for entry in page["data"]:
                slug = entry.get("model")
                if not entry.get("hidden") and valid_model(slug):
                    models[slug] = None
                    levels = entry.get("supportedReasoningEfforts")
                    if isinstance(levels, list):
                        allowed = [
                            level
                            for level in EFFORTS
                            if any(
                                isinstance(v, dict)
                                and v.get("reasoningEffort") == level
                                for v in levels
                            )
                        ]
                        if allowed:
                            efforts[slug] = allowed
                            if entry.get("isDefault") is True:
                                efforts["subscription-default"] = allowed
            cursor = page.get("nextCursor")
            if cursor is None:
                return dict(models=list(models), efforts=efforts)
            if not isinstance(cursor, str) or not cursor:
                raise ValueError
            params["cursor"] = cursor
        raise ValueError
    if quota:
        send(id=2, method="account/rateLimits/read", params={})
        return receive(2)["rateLimits"]
    send(id=2, method="account/read", params=dict(refreshToken=True))
    return receive(2)["account"]


def account(process):
    info = _read(process)
    if info is None:
        return "login_required"
    return "account_detected" if info.get("type") == "chatgpt" else "unavailable"


def weekly(snapshot):
    """Only the default account bucket. Discard identity, credit and plan fields."""
    bucket = snapshot.get("limitId") or "codex"
    if bucket != "codex":
        return None
    for name in ("primary", "secondary"):
        window = snapshot.get(name) or {}
        used, reset = window.get("usedPercent"), window.get("resetsAt")
        if (
            window.get("windowDurationMins") == 10080
            and type(used) is int
            and 0 <= used <= 100
            and type(reset) is int
            and 0 < reset < 10**11
        ):
            return dict(used=used, reset=reset, sampled=int(time.time()))


def sample_weekly():
    # Called under the exclusive profile lock, outside the agent workspace.
    try:
        with subprocess.Popen(
            session.BASE + ["app-server"],
            cwd="/",
            env=session.ENV,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        ) as process:
            try:
                return weekly(_read(process, quota=True))
            finally:
                session.stop_group(process.pid)
    except (OSError, KeyError, TypeError, ValueError, AttributeError, RecursionError):
        return None


def valid_model(slug):
    return isinstance(slug, str) and bool(
        re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}", slug)
    )


def run(key, *, catalog=False):
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError
    root = session.PROFILE.parent / "turns"
    root.mkdir(mode=0o700, exist_ok=True)
    with session.auxiliary_lock(root), (root / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if any((root / name).exists() for name in ("pending", "pending-2", "pairing-incomplete")):
            return "blocked"
        status = subscription.inspect(session.CLI, session.PROFILE)
        if status == "login_required":
            return status
        if status != "session_detected":
            return "unavailable"
        Path(session.ENV["TMPDIR"]).mkdir(mode=0o700, exist_ok=True)
        # A replacement Pod cannot repeat even a partially completed refresh.
        if not catalog:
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
                return _read(process, catalog=True) if catalog else account(process)
            finally:
                process.terminate()
                try:
                    process.wait(3)
                except subprocess.TimeoutExpired:
                    process.kill()


def model_report(key):
    try:
        result = run(key, catalog=True)
        if isinstance(result, dict) and result["models"]:
            # Kubernetes termination messages are limited to 4 KiB.
            for details in (dict(efforts=result["efforts"]), {}):
                frame = session.encode(
                    dict(binding=key, models=result["models"], **details)
                )
                if len(frame) <= 4096:
                    return frame
    except Exception:
        pass
    return session.encode(dict(binding=key, models=[]))


def report(key):
    try:
        status = run(key)
    except Exception:
        status = "unavailable"
    return session.encode(dict(binding=key, status=status))
