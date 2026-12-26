"""Private Codex App Server client for subscription turns with external auth."""

import contextlib
import hashlib
import json
import os
import select
import subprocess
import tempfile
import time
from collections import deque

from . import session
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


def _digest(value):
    return hashlib.sha256(session.encode(value)).hexdigest()


def _charge(previous, total):
    keys = ("inputTokens", "outputTokens", "cachedInputTokens", "reasoningOutputTokens")
    if not all(type(total[k]) is int and 0 <= total[k] < 2**63 for k in keys):
        raise ValueError("invalid Codex totals")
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
        raise ValueError("missing or inconsistent Codex usage")
    return usage


class Server:
    """One isolated process. Only the profile owner can rotate credentials."""

    def __init__(self):
        self.delta = None
        self.activity = deque(maxlen=64)
        self.refreshed = False
        self.access_hash = None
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

    def start(self, args, *, cwd=None, values=None, **options):
        # Keep client databases and logs outside the agent sandbox.
        home = self.resources.enter_context(
            tempfile.TemporaryDirectory(dir=session.PROFILE.parent / "turns")
        )
        args = args + ["-c", 'cli_auth_credentials_store="ephemeral"', "app-server"]
        env = dict(session.ENV, CODEX_HOME=home, **(values or {}))
        if cwd is None:
            env.update(HOME=home, TMPDIR=home)
        self.process = self.resources.enter_context(
            subprocess.Popen(
                args,
                cwd=cwd or home,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        )
        self.resources.callback(session.stop_group, self.process.pid)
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
            **options,
        )
        if cwd is not None and result["thread"]["cwd"] != str(cwd):
            raise ValueError("unexpected research working directory")
        self.thread = result["thread"]["id"]
        if not self.thread:
            raise ValueError("missing Codex thread")

    def _login(self):
        grant = _grant()
        if self.thread and self.account != grant["chatgptAccountId"]:
            raise RenewalRequired("account changed")
        if self.thread and self.access_hash == _digest(grant):
            return
        result = self._rpc("account/login/start", type="chatgptAuthTokens", **grant)
        if result.get("type") != "chatgptAuthTokens":
            raise RenewalRequired("Codex authentication failed")
        self.account = grant["chatgptAccountId"]
        self.access_hash = _digest(grant)

    def _send(self, value):
        data = memoryview(session.encode(value) + b"\n")
        pipe = self.process.stdin.fileno()
        while data:
            wait = self.deadline - time.monotonic()
            if wait <= 0 or not select.select([], [pipe], [], wait)[1]:
                raise TimeoutError("Codex request timed out")
            data = data[os.write(pipe, data) :]

    monitor = None

    def _receive(self):
        while True:
            while b"\n" not in self.buffer:
                wait = self.deadline - time.monotonic()
                if wait <= 0:
                    raise TimeoutError("Codex response timed out")
                if not select.select(
                    [self.process.stdout],
                    [],
                    [],
                    min(1, wait) if self.monitor else wait,
                )[0]:
                    if self.monitor:
                        self.monitor()
                        continue
                    raise TimeoutError("Codex response timed out")
                chunk = os.read(self.process.stdout.fileno(), 65536)
                if not chunk or len(self.buffer) + len(chunk) > 2**21:
                    raise ValueError("invalid Codex frame")
                self.buffer += chunk
            line, self.buffer = self.buffer.split(b"\n", 1)
            event = json.loads(line)
            if "id" not in event or "method" not in event:
                return event
            if event["method"] != "account/chatgptAuthTokens/refresh":
                raise ValueError("unsupported Codex request")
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
                    raise RuntimeError("Codex request failed")
                return event["result"]
        raise ValueError("too many Codex notifications")

    def _reply(self, message):
        started = self._rpc(
            "turn/start", threadId=self.thread, input=[dict(type="text", text=message)]
        )
        turn = started["turn"]["id"]
        total = None
        text = ""
        if self.monitor:
            self.monitor(turn, "turn/started")
        notifications = 0
        while self.monitor or notifications < 8192:
            notifications += 1
            event = self._receive()
            if self.monitor:
                self.monitor()
            params = event.get("params", {})
            if params.get("threadId") != self.thread:
                continue
            method = event.get("method")
            if method == "turn/completed" and params["turn"]["id"] == turn:
                if total is None:
                    raise ValueError("missing Codex receipt")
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
            if self.monitor:
                self.monitor(turn, method, params)
            if method == "item/agentMessage/delta" and self.delta:
                self.delta(params["delta"])
            if method == "thread/tokenUsage/updated":
                total = params["tokenUsage"]["total"]
            if method == "item/completed":
                item = params["item"]
                if item["type"] == "agentMessage":
                    text = item["text"]
                elif item["type"] in ("commandExecution", "fileChange"):
                    status = item.get("exitCode")
                    self.activity.append(
                        dict(
                            type="item.completed",
                            item=dict(
                                type=(
                                    "command_execution"
                                    if item["type"] == "commandExecution"
                                    else "file_change"
                                ),
                                status=session.excerpt(item.get("status", ""), 40),
                                exit_code=(
                                    status
                                    if type(status) is int and -256 <= status <= 255
                                    else None
                                ),
                                output=session.excerpt(
                                    item.get("aggregatedOutput", ""), 512
                                ),
                            ),
                        )
                    )
        raise ValueError("Codex event limit")


def research(spec, values=None, hosts=None):
    """Use the approved research profile with no access to a refresh token."""
    from .mcp.registry import launcher

    role = spec["mcp"].get("profile", spec["role"])
    args = (
        session.BASE
        + session.environment_args(values, hosts)
        + session.tool_args(spec)
        + launcher(role)
        + [
            "-c",
            "model_reasoning_effort=" + json.dumps(spec["effort"]),
        ]
    )
    options = (
        {} if spec["model"] == "subscription-default" else {"model": spec["model"]}
    )
    try:
        with Server() as server:
            server.deadline = time.monotonic() + spec["timeout"]
            server.start(
                args,
                cwd=session.WORK,
                **({"values": values} if values else {}),
                **options,
            )
            reply = server._reply(session.prompt(spec, values, hosts).decode())
    except RenewalRequired:
        return [dict(type="error", message="token expired")], -1
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
    ):
        return [], -1
    # Feed the ordinary workspace collector and receipt verifier exactly one
    # terminal event. Never synthesize usage from a partial stream.
    events = [
        dict(type="thread.started", thread_id=reply["thread"]),
        dict(type="turn.started"),
        *server.activity,
        dict(
            type="item.completed", item=dict(type="agent_message", text=reply["text"])
        ),
        dict(type="turn.completed", usage=reply["usage"]),
    ]
    return events, 0 if reply["state"] == "finished" else 1
