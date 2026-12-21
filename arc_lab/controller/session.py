"""One reserved subscription turn. The trusted launcher owns the persistent journal."""

import fcntl
import hashlib
import json
import os
import subprocess
from pathlib import Path
from uuid import UUID

from ..role_profiles import selection
from ..token_usage import counts, exec_receipt
from . import subscription

CLI = Path("/opt/tools/codex")
PROFILE = Path("/profile/private")
WORK = Path("/work")
HELPERS = {
    Path(
        "/opt/tools/codex-code-mode-host"
    ): "ce6427e9edfadc3bf1fbc0c60b4724eff534e4dabd1193185897c87ce5838da8",
    Path(
        "/usr/bin/bwrap"
    ): "da9054d94cd60449bc998be430706ccd9d3fb8a1fcde0df86cbf134150e2848a",
}
BASE = [
    str(CLI),
    "-a",
    "never",
    "-c",
    "project_doc_max_bytes=0",
    "--disable",
    "plugins",
    "--disable",
    "multi_agent",
    "--disable",
    "multi_agent_v2",
    "--disable",
    "view_image",
    "--disable",
    "shell_snapshot",
    "-c",
    'web_search="disabled"',
    "-c",
    'permissions.arc.extends=":read-only"',
    "-c",
    'permissions.arc.filesystem={"/profile"="deny","/work"="write"}',
    "-c",
    'default_permissions="arc"',
    "-c",
    'forced_login_method="chatgpt"',
    "-c",
    'model_provider="openai"',
]
ENV = dict(HOME=str(WORK), CODEX_HOME=str(PROFILE), PATH="/usr/bin:/bin")


def encode(data):
    return json.dumps(
        data, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def preflight():
    for path, expected in HELPERS.items():
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != expected:
                raise RuntimeError("unapproved sandbox helper")
    status = subscription.inspect(CLI, PROFILE)
    if status != "session_detected":
        raise RuntimeError(status)
    # No credential bytes enter stdout. Fail before launching the provider request.
    check = """test ! -x /profile/private
test ! -r /profile/private/auth.json
test ! -e /var/run/secrets/kubernetes.io/serviceaccount/token
grep -qx 'bwrap//&unpriv_bwrap (enforce)' /proc/self/attr/current
grep -Eq '^CapEff:[[:space:]]+0+$' /proc/self/status
grep -Eq '^Seccomp:[[:space:]]+2$' /proc/self/status"""
    subprocess.run(
        BASE + ["sandbox", "-P", "arc", "--", "sh", "-ec", check],
        cwd=WORK,
        env=ENV,
        timeout=20,
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def invoke(spec):
    model = (
        [] if spec["model"] == "subscription-default" else ["--model", spec["model"]]
    )
    args = BASE + [
        "-c",
        "model_reasoning_effort=" + json.dumps(spec["effort"]),
        "exec",
        *model,
        "--ephemeral",
        "--json",
        "--ignore-rules",
        "--ignore-user-config",
        "--skip-git-repo-check",
        "-",
    ]
    prompt = encode(
        dict(
            role=spec["role"],
            packet=spec["packet"],
            format="Return exactly one JSON object matching the requested contract.",
        )
    )
    process = subprocess.run(
        args,
        input=prompt,
        cwd=WORK,
        env=ENV,
        timeout=spec["timeout"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    events = [json.loads(line) for line in process.stdout.splitlines() if line.strip()]
    return events, process.returncode


def result(events, code):
    receipt = exec_receipt(events, successful_exit=code == 0)
    usage = counts(receipt.get("usage"))
    if (
        not usage
        or not receipt.get("thread")
        or sum(e.get("type") == "turn.started" for e in events) != 1
        or sum(e.get("type") == "thread.started" for e in events) != 1
    ):
        messages = json.dumps(
            [e for e in events if e.get("type") in ("error", "turn.failed")]
        ).lower()
        hints = (
            "unauthorized",
            "forbidden",
            "unsupported",
            "not supported",
            "model",
            "quota",
            "limit",
            "connection",
            "proxy",
            "timeout",
            "configuration",
            "certificate",
            "rate",
            "network",
            "400",
            "401",
            "403",
            "404",
            "429",
            "500",
            "502",
            "503",
            "websocket",
            "stream",
            "blocked",
        )
        return {
            "state": "unknown",
            "exit": code,
            "diagnostic": [h for h in hints if h in messages],
            "started": any(e.get("type") == "turn.started" for e in events),
        }
    record = dict(
        state="failed",
        input_tokens=usage[0],
        output_tokens=usage[1],
        receipt=hashlib.sha256(receipt["thread"].encode()).hexdigest(),
    )
    if code:
        return record
    messages = [
        event.get("item") for event in events if event.get("type") == "item.completed"
    ]
    if (
        not messages
        or not isinstance(messages[-1], dict)
        or messages[-1].get("type") != "agent_message"
    ):
        return record
    try:
        value = json.loads(messages[-1]["text"])
        if isinstance(value, dict) and len(encode(value)) <= 65536:
            record.update(state="finished", value=value)
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    return record


def sync_directory(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save(path, record):
    tmp = path.with_suffix(".partial")
    with tmp.open("xb") as handle:
        handle.write(encode(record))
        handle.flush()
        os.fsync(handle.fileno())
    tmp.replace(path)
    sync_directory(path.parent)


def execute(spec):
    """Run only after controller admission. A lost result must never launch a second turn."""
    if set(spec) != {"operation", "role", "model", "effort", "packet", "timeout"}:
        raise ValueError("invalid turn fields")
    selection(spec["role"], spec["model"], spec["effort"])
    op = spec["operation"]
    if (
        not spec["model"]
        or str(UUID(op)) != op
        or type(spec["timeout"]) is not int
        or not 1 <= spec["timeout"] <= 350
        or not isinstance(spec["packet"], dict)
        or len(encode(spec)) > 262144
    ):
        raise ValueError("invalid turn bounds")
    key = hashlib.sha256(encode(spec)).hexdigest()
    root = PROFILE.parent / "turns"
    root.mkdir(mode=0o700, exist_ok=True)
    sync_directory(root.parent)
    with (root / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        target = root / (op + "-" + spec["role"] + ".json")
        pending = root / "pending"
        if target.exists():
            saved = json.loads(target.read_bytes())
            if saved.get("binding") != key:
                raise ValueError("operation binding changed")
            if pending.exists() and json.loads(pending.read_bytes()) == key:
                pending.unlink()
                sync_directory(root)
            return saved
        if pending.exists():
            raise RuntimeError("unresolved subscription usage")
        preflight()
        save(pending, key)
        events, code = invoke(spec)
        record = dict(
            operation=op, role=spec["role"], binding=key, **result(events, code)
        )
        if record["state"] != "unknown":
            save(target, record)
            pending.unlink()
            sync_directory(root)
        return record
