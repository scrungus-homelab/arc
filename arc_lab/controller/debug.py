"""Transient workspace debug relay. No subscriptions, storage or listener by default."""

import contextlib
import fcntl
import json
import re
import secrets
import select
import socket
import sys
import time
from pathlib import Path

ROOT = Path("/tmp/arc-operator-debug")
MAX_FRAME = 5 << 20
# Never include authentication exchanges, raw reasoning or encrypted model state.
SENSITIVE = re.compile(
    r"authorization|cookie|password|passwd|credential|secret|privatekey|apikey|"
    r"accesstoken|refreshtoken|idtoken|sessiontoken|encryptedcontent|reasoningtext"
)
CREDENTIAL = re.compile(
    r"(?i)\b(?:bearer\s+|sk-[a-z0-9_-]{6}|gh[pousr]_|github_pat_|eyJ[\w-]{10}\.)"
    r"|(?:password|api[_-]?key|secret|token|authorization|cookie)[\"']?\s*[:=]\s*\S"
    r"|://[^\s/]+:[^\s/]+@|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)
HIDDEN = {"reasoning", "rawResponseItem", "encryptedContent"}


def clean(value, withheld=()):
    if isinstance(value, str):
        if value.startswith("data:image/"):
            return "[inline image omitted]"
        if CREDENTIAL.search(value) or any(s and s in value for s in withheld):
            return "[redacted]"
        return value
    if isinstance(value, list):
        return [clean(v, withheld) for v in value]
    if isinstance(value, dict):
        if value.get("type") == "reasoning":
            # Only the user-facing CLI summary, never reasoning content or deltas.
            summary = value.get("summary")
            if isinstance(summary, list) and all(isinstance(s, str) for s in summary):
                return {"type": "summary", "summary": clean(summary, withheld)}
        if isinstance(value.get("type"), str) and value["type"] in HIDDEN:
            return "[excluded]"
        result = {}
        for k, v in value.items():
            key = re.sub("[^a-z]", "", k.lower())
            if key in (
                "token",
                "auth",
                "env",
                "environment",
                "reasoning",
            ) or SENSITIVE.search(key):
                result[clean(k, withheld)] = "[redacted]"
            else:
                result[clean(k, withheld)] = clean(v, withheld)
        return result
    return value


def active():
    """An operator must be attached, with a live exclusive lease."""
    try:
        with (ROOT / "lease").open() as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                run, expiry = f.read(128).split()
                if re.fullmatch("[a-f0-9]{32}", run) and time.time() < float(expiry):
                    return run
    except (OSError, ValueError, OverflowError):
        pass
    return None


def forward(run, event):
    """Best effort only. A stalled operator cannot hold up a campaign."""
    try:
        if not run or active() != run:
            return False
        raw = json.dumps(
            event, allow_nan=False, ensure_ascii=False, separators=(",", ":")
        ).encode()
        if len(raw) > MAX_FRAME:
            return False
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(0.25)
            conn.connect(str(ROOT / run))
            conn.sendall(raw)
        return True
    except (OSError, ValueError, TypeError, RecursionError):
        return False


def identity(db, token):
    from .mcp import api

    chat = api.chat_grant(db, token)
    if chat:
        return {"operation": str(chat["request"]), "role": "chat"}, chat.get("campaign")
    turn = api.research_turn(db, token, lock=False)
    if not turn or turn["cancel_reason"]:
        return None, None
    info = {k: str(turn[k]) for k in ("operation", "attempt")}
    info["role"] = api.registry.profile(turn["role"], turn["spec"])
    return info, turn["campaign"]


def receive(db, token, body):
    """Derive identity from the same live grant used by the turn API."""
    run = active()
    if not run or body.get("run") != run or not re.fullmatch("[a-f0-9]{64}", token):
        return False
    info, _ = identity(db, token)
    if not info:
        return False
    return forward(
        run, {"source": "codex", **info, "batch": clean(body["batch"], (token,))}
    )


def tool(db, token, request, reply):
    """Include the actual controller response, even when a tool runs off-thread."""
    if set(request) != {"name", "arguments"} or not (run := active()):
        return
    try:
        from . import agent_env

        info, campaign = identity(db, token)
        if not info:
            return
        values = (
            agent_env.resolve(db, campaign) if campaign and agent_env.enabled() else {}
        )
        content = clean({"request": request, "reply": reply}, (token, *values.values()))
        forward(run, {"source": "mcp", **info, **content})
    except Exception:  # noqa: BLE001 - a recording failure cannot invalidate a committed tool
        forward(run, {"source": "debug", "event": "tool_gap"})


def relay(seconds, source, output):
    """One reader in the controller pod. Closing operator stdin revokes recording."""
    if not 1 <= seconds <= 3600:
        raise ValueError("invalid recording duration")
    ROOT.mkdir(mode=0o700, exist_ok=True)
    run = secrets.token_hex(16)
    path = ROOT / run
    deadline = time.monotonic() + seconds
    with (
        (ROOT / "lease").open("a+") as lease,
        socket.socket(socket.AF_UNIX) as listener,
    ):
        fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for stale in ROOT.iterdir():
            if re.fullmatch("[a-f0-9]{32}", stale.name) and stale.is_socket():
                stale.unlink()
        listener.bind(str(path))
        try:
            listener.listen(8)
            lease.truncate(0)
            lease.write(f"{run} {time.time() + seconds}")
            lease.flush()
            output.write(b'{"source":"debug","event":"ready"}\n')
            output.flush()
            while (left := deadline - time.monotonic()) > 0:
                ready, _, _ = select.select([source, listener], [], [], left)
                if source in ready or not ready:
                    break
                with listener.accept()[0] as peer:
                    peer.settimeout(1)
                    try:
                        with peer.makefile("rb") as stream:
                            frame = stream.read(MAX_FRAME + 1)
                        if len(frame) <= MAX_FRAME and isinstance(
                            json.loads(frame), dict
                        ):
                            output.write(frame + b"\n")
                            output.flush()
                    except (
                        TimeoutError,
                        ConnectionResetError,
                        ValueError,
                        RecursionError,
                    ):
                        continue
        finally:
            path.unlink(missing_ok=True)
            lease.truncate(0)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--debug":
        raise SystemExit("Use tools/debug_workspace.py --debug")
    with contextlib.suppress(BrokenPipeError):
        relay(int(sys.argv[2]), sys.stdin.buffer, sys.stdout.buffer)
