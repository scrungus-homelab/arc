"""Trusted subscription runtime for a bounded, independent conversation.

Only trusted callers select the scope and chat allowance. No arbitrary RPC,
credential, model-provider configuration or filesystem path comes from chat.
"""

import contextlib
import fcntl
import json
import sqlite3
import time
import uuid

from . import session, subscription
from .codex_server import RenewalRequired, Server, _digest, _grant
from ..token_usage import counts


@contextlib.contextmanager
def _exclusive(root):
    root.parent.mkdir(mode=0o700, exist_ok=True)
    root.mkdir(mode=0o700, exist_ok=True)
    with (root.parent / "chat.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (root.parent / "pairing-incomplete").exists():
            raise RenewalRequired("device login incomplete")
        yield


class Conversation(Server):
    """One warm app-server per caller-bound thread. Release it on idle."""

    def __init__(self, scope):
        super().__init__()
        # The controller supplies an opaque ID bound to user, repository and draft/campaign.
        self.scope = str(uuid.UUID(scope))
        self.root = session.PROFILE.parent / "turns" / "chat"

    def _start(self):
        if subscription.inspect(session.CLI, session.PROFILE) != "session_detected":
            raise RenewalRequired("login required")
        args = [
            'permissions.arc.filesystem={"/profile"="deny","/work"="deny","/tmp/arc-chat"="deny","/transfer-tls"="deny"}'
            if option.startswith("permissions.arc.filesystem=")
            else option
            for option in session.BASE
        ] + [
            "-c",
            'model_reasoning_effort="low"',
            "--disable",
            "shell_tool",
            "--disable",
            "apps",
            "--disable",
            "unified_exec",
        ]
        if getattr(self, "tools", None):
            from .mcp.registry import launcher

            args += launcher(self.tools)
        self.start(
            args,
            developerInstructions="Answer questions only. Do not run commands or change files.",
        )

    def reply(self, operation, message, *, allowance, timeout=60):
        """Admission ceiling counts only this scope's chat usage. Never retry unknown work."""
        operation = str(uuid.UUID(operation))
        if (
            type(message) is not str
            or not message.strip()
            or len(message.encode()) > 65536
            or type(allowance) is not int
            or allowance < 1
            or type(timeout) is not int
            or not 1 <= timeout <= 300
        ):
            raise ValueError("invalid chat request")
        with (
            _exclusive(self.root),
            contextlib.closing(sqlite3.connect(self.root / "usage.db")) as db,
        ):
            self.deadline = time.monotonic() + timeout
            self.refreshed = False
            account = _grant()["chatgptAccountId"]
            if self.thread and self.account != account:
                raise RenewalRequired("account changed")
            binding = _digest([account, self.scope, message])
            db.execute("""CREATE TABLE IF NOT EXISTS replies(
                operation TEXT PRIMARY KEY, scope TEXT NOT NULL, binding TEXT NOT NULL,
                charge INTEGER, result BLOB)""")
            old = db.execute(
                "SELECT binding,result FROM replies WHERE operation=?", (operation,)
            ).fetchone()
            if old and old[0] != binding:
                raise ValueError("chat operation conflict")
            if old and old[1] is not None:
                return json.loads(old[1])
            if db.execute(
                "SELECT 1 FROM replies WHERE charge IS NULL LIMIT 1"
            ).fetchone():
                raise RuntimeError("unresolved chat usage")
            (spent,) = db.execute(
                "SELECT coalesce(sum(charge),0) FROM replies WHERE scope=?",
                (self.scope,),
            ).fetchone()
            if spent >= allowance:
                raise RuntimeError("chat allowance exhausted")
            if self.process is None:
                self._start()
            else:
                self._login()
            with db:
                db.execute(
                    "INSERT INTO replies(operation,scope,binding) VALUES(?,?,?)",
                    (operation, self.scope, binding),
                )
            try:
                result = self._reply(message)
            except BaseException:
                # Do not let an abandoned request continue in the background.
                self.resources.close()
                raise
            charge = sum(counts(result["usage"]))
            with db:
                db.execute(
                    "UPDATE replies SET charge=?,result=? WHERE operation=?",
                    (charge, session.encode(result), operation),
                )
            return result


def lookup(scope, request):
    """Recover only a matching durable reply. Never retry a paid request."""
    root = session.PROFILE.parent / "turns" / "chat"
    with _exclusive(root):
        if not (root / "usage.db").exists():
            return None
        with contextlib.closing(sqlite3.connect(root / "usage.db")) as db:
            row = db.execute(
                "SELECT scope,result FROM replies WHERE operation=?", (request,)
            ).fetchone()
            if row is None:
                return None
            if row[0] != scope or row[1] is None:
                raise RuntimeError("unresolved chat usage")
            return json.loads(row[1])


def serve(key):
    import re
    import resource
    import socket
    from . import device, transfer

    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    device.check(re.fullmatch("[0-9a-f]{64}", key))
    identity = [key, *[(transfer.CERTS / k).read_text() for k in device.FIELDS]]
    with socket.create_server(("0.0.0.0", 8443)) as listener:
        listener.settimeout(35)
        sock, _ = listener.accept()
        with sock:
            sock.settimeout(10)
            with transfer.context(True).wrap_socket(sock, server_side=True) as channel:
                device.check(
                    ("DNS", "arc-scheduler") in channel.getpeercert()["subjectAltName"]
                )
                device.send(channel, ["chat-v1", *identity])
                channel.settimeout(60)
                exchange(channel)


def exchange(channel):
    from . import device, transfer

    with contextlib.ExitStack() as stack:
        client = None
        for _ in range(16):
            packet = device.receive(channel, 1 << 20)
            if packet == {"close": True}:
                return
            scope = str(uuid.UUID(packet["thread"]))
            operation = str(uuid.UUID(packet["request"]))
            if not client:
                client = stack.enter_context(Conversation(scope))
            if client.scope != scope:
                raise ValueError("thread mismatch")

            def send(**fields):
                transfer.send(
                    channel, session.encode(dict(request=operation, **fields))
                )

            if packet.get("recover"):
                result = lookup(scope, operation)
            else:

                def delta(text):
                    if 0 < len(text) <= 8192:
                        send(delta=text)

                if "mcp" in packet:
                    from pathlib import Path

                    directory = Path("/tmp/arc-chat")
                    directory.mkdir(mode=0o700, exist_ok=True)
                    tmp = directory / "next"
                    tmp.write_bytes(session.encode(packet["mcp"]))
                    tmp.replace(directory / "config.json")
                    client.tools = packet["mcp"]["profile"]
                client.delta = delta
                try:
                    result = client.reply(
                        operation,
                        packet["message"],
                        allowance=packet["allowance"],
                        timeout=100,
                    )
                except (OSError, ValueError, RuntimeError):
                    result = lookup(scope, operation)
            send(result=result)
            if not result or result["state"] != "finished":
                return
