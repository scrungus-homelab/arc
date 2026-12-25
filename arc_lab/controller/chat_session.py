"""Trusted subscription runtime for a bounded, independent conversation.

Only trusted callers select the scope and chat allowance. No arbitrary RPC,
credential, model-provider configuration or filesystem path comes from chat.
"""

import contextlib
import fcntl
import hashlib
import json
import os
import select
import sqlite3
import subprocess
import tempfile
import time
import uuid

from . import session, subscription
from ..token_usage import counts


class RenewalRequired(RuntimeError):
    """Only the existing profile owner may renew credentials."""


def _grant():
    # Inside the trusted profile mount only. A private app-server gets no
    # refresh credential and cannot overwrite the managed login.
    try:
        profile = json.loads((session.PROFILE / "auth.json").read_bytes())
        tokens = profile["tokens"]
        account, access = tokens["account_id"], tokens["access_token"]
        if profile.get("auth_mode", "chatgpt") == "chatgpt" and all(
            type(v) is str and 0 < len(v) <= 32768 for v in (account, access)
        ):
            return dict(chatgptAccountId=account, accessToken=access)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    raise RenewalRequired("managed login unavailable")


@contextlib.contextmanager
def _exclusive(root):
    root.parent.mkdir(mode=0o700, exist_ok=True)
    root.mkdir(mode=0o700, exist_ok=True)
    with (root.parent / "chat.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (root.parent / "pairing-incomplete").exists():
            raise RenewalRequired("device login incomplete")
        yield


def _digest(value):
    return hashlib.sha256(session.encode(value)).hexdigest()


def _charge(previous, total):
    keys = ("inputTokens", "outputTokens", "cachedInputTokens", "reasoningOutputTokens")
    if not all(type(total[k]) is int and 0 <= total[k] < 2**63 for k in keys):
        raise ValueError("invalid chat totals")
    delta = [total[k] - previous.get(k, 0) for k in keys]
    usage = dict(
        zip(
            (
                "input_tokens",
                "output_tokens",
                "cached_input_tokens",
                "reasoning_output_tokens",
            ),
            delta,
        )
    )
    if not counts(usage):
        raise ValueError("missing or inconsistent chat usage")
    return usage


class Conversation:
    """One warm app-server per caller-bound thread. Release it on idle."""

    def __init__(self, scope):
        # The controller supplies an opaque ID bound to user, repository and draft/campaign.
        self.scope = str(uuid.UUID(scope))
        self.root = session.PROFILE.parent / "turns" / "chat"
        self.thread = None
        self.previous = {}
        self.seq = 0
        self.buffer = b""
        self.process = None

    def __enter__(self):
        self.resources = contextlib.ExitStack()
        return self

    def __exit__(self, *exc):
        self.resources.close()
        self.access_hash = None

    def _start(self):
        if subscription.inspect(session.CLI, session.PROFILE) != "session_detected":
            raise RenewalRequired("login required")
        home = self.resources.enter_context(tempfile.TemporaryDirectory())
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
            "-c",
            'cli_auth_credentials_store="ephemeral"',
            "app-server",
        ]
        env = dict(session.ENV, HOME=home, TMPDIR=home, CODEX_HOME=home)
        self.process = self.resources.enter_context(
            subprocess.Popen(
                args,
                cwd=home,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        )
        self.resources.callback(self.process.kill)
        os.set_blocking(self.process.stdin.fileno(), False)
        self._rpc(
            "initialize",
            clientInfo=dict(name="arc", version="1"),
            capabilities=dict(experimentalApi=True),
        )
        self._send(dict(method="initialized"))
        self._login()
        result = self._rpc(
            "thread/start",
            ephemeral=True,
            approvalPolicy="never",
            developerInstructions="Answer questions only. Do not run commands or change files.",
        )
        self.thread = result["thread"]["id"]
        if not self.thread:
            raise ValueError("missing chat thread")

    def _login(self):
        grant = _grant()
        if self.thread and self.account != grant["chatgptAccountId"]:
            raise RenewalRequired("account changed")
        if self.thread and self.access_hash == _digest(grant):
            return
        result = self._rpc("account/login/start", type="chatgptAuthTokens", **grant)
        if result.get("type") != "chatgptAuthTokens":
            raise RenewalRequired("chat authentication failed")
        self.account = grant["chatgptAccountId"]
        self.access_hash = _digest(grant)

    def _send(self, value):
        data = memoryview(session.encode(value) + b"\n")
        pipe = self.process.stdin.fileno()
        while data:
            wait = self.deadline - time.monotonic()
            if wait <= 0 or not select.select([], [pipe], [], wait)[1]:
                raise TimeoutError("chat request timed out")
            data = data[os.write(pipe, data) :]

    def _receive(self):
        while True:
            while b"\n" not in self.buffer:
                wait = self.deadline - time.monotonic()
                if (
                    wait <= 0
                    or not select.select([self.process.stdout], [], [], wait)[0]
                ):
                    raise TimeoutError("chat response timed out")
                chunk = os.read(self.process.stdout.fileno(), 65536)
                if not chunk or len(self.buffer) + len(chunk) > 2**21:
                    raise ValueError("invalid chat frame")
                self.buffer += chunk
            line, self.buffer = self.buffer.split(b"\n", 1)
            event = json.loads(line)
            if "id" not in event or "method" not in event:
                return event
            if event["method"] != "account/chatgptAuthTokens/refresh":
                raise ValueError("unsupported chat request")
            grant = _grant()
            if (
                self.refreshed
                or grant["chatgptAccountId"] != self.account
                or event["params"].get("previousAccountId") != self.account
                or _digest(grant) == self.access_hash
            ):
                raise RenewalRequired("await managed renewal")
            self.refreshed = True
            self.access_hash = _digest(grant)
            self._send(dict(id=event["id"], result=grant))

    def _rpc(self, method, **params):
        self.seq += 1
        self._send(dict(id=self.seq, method=method, params=params))
        for _ in range(256):
            event = self._receive()
            if "id" in event:
                if event["id"] != self.seq or "error" in event:
                    raise RuntimeError("chat request failed")
                return event["result"]
        raise ValueError("too many chat notifications")

    def _reply(self, message):
        started = self._rpc(
            "turn/start", threadId=self.thread, input=[dict(type="text", text=message)]
        )
        turn = started["turn"]["id"]
        total = None
        text = ""
        for _ in range(8192):
            event = self._receive()
            params = event.get("params", {})
            if params.get("threadId") != self.thread:
                continue
            method = event.get("method")
            if method == "turn/completed" and params["turn"]["id"] == turn:
                if total is None:
                    raise ValueError("missing chat receipt")
                usage = _charge(self.previous, total)
                self.previous = total
                ok = params["turn"]["status"] == "completed" and 0 < len(text) <= 65536
                return dict(
                    state="finished" if ok else "failed",
                    usage=usage,
                    text=text if ok else "",
                    turn=turn,
                    thread=self.thread,
                )
            if params.get("turnId") != turn:
                continue
            if method == "thread/tokenUsage/updated":
                total = params["tokenUsage"]["total"]
            if method == "item/completed" and params["item"]["type"] == "agentMessage":
                text = params["item"]["text"]
        raise ValueError("chat event limit")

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
