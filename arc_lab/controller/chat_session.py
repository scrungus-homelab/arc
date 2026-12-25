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
            'permissions.arc.filesystem={"/profile"="deny","/work"="deny"}'
            if option.startswith("permissions.arc.filesystem=")
            else option
            for option in session.BASE
        ] + [
            "--disable",
            "shell_tool",
            "--disable",
            "apps",
            "--disable",
            "unified_exec",
        ]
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
