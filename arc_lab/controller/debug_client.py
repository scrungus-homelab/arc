"""Optional, bounded debug stream from the trusted launcher to its controller."""

import contextlib
import json
import queue
import re
import sqlite3
import threading
import time
from pathlib import Path

from .debug import clean
from .mcp import client

MAX_PENDING = 8 << 20
MAX_BATCH = 4 << 20
NOTIFICATIONS = {
    "thread/tokenUsage/updated",
    "turn/started",
    "turn/completed",
    "turn/diff/updated",
    "turn/plan/updated",
    "item/started",
    "item/completed",
    "error",
    "warning",
    "thread/compacted",
    "thread/status/changed",
    "item/mcpToolCall/progress",
}


# Code-mode invocations and their results can have no ordinary item event.
# Project only tool fields. Never record a raw envelope or provider metadata.
TOOL_FIELDS = {
    "function_call": ("name", "namespace", "arguments"),
    "custom_tool_call": ("name", "input"),
    "function_call_output": ("output",),
    "custom_tool_call_output": ("output",),
    "local_shell_call": ("action",),
    "web_search_call": ("action",),
    "tool_search_call": ("arguments",),
    "tool_search_output": ("tools",),
}


def tool_event(recorder, params):
    if not isinstance(params, dict) or not isinstance(params.get("item"), dict):
        return
    item = params["item"]
    kind = item.get("type")
    if not isinstance(kind, str) or kind not in TOOL_FIELDS:
        return
    keys = ("type", "id", "call_id", "status", *TOOL_FIELDS[kind])
    recorder.record(
        "tool",
        {
            "threadId": params.get("threadId"),
            "turnId": params.get("turnId"),
            "item": {k: item[k] for k in keys if k in item},
        },
    )


class Recorder:
    def __init__(self, config, values):
        self.config = config
        self.withheld = (config["token"], *values.values())
        self.lock = threading.Lock()
        self.pending = queue.Queue(maxsize=256)
        self.bytes = self.seq = self.dropped = 0
        self.closed = threading.Event()
        self.worker = threading.Thread(target=self.send, daemon=True)
        self.worker.start()

    def record(self, kind, data):
        if self.closed.is_set():
            return
        with self.lock:
            self.seq += 1
            try:
                entry = {
                    "seq": self.seq,
                    "ns": time.time_ns(),
                    "kind": kind,
                    "data": clean(data, self.withheld),
                }
                size = len(json.dumps(entry, allow_nan=False).encode())
                if size > MAX_BATCH or self.bytes + size > MAX_PENDING:
                    self.dropped += 1
                    return
                self.pending.put_nowait((size, entry))
                self.bytes += size
            except Exception:  # noqa: BLE001 - diagnostics must never affect execution
                self.dropped += 1

    def send(self):
        batch, size = [], 0

        def flush():
            nonlocal batch, size
            try:
                response = client.post(
                    self.config,
                    {"run": self.config["debug"], "batch": batch},
                    debug=True,
                )
                if response.get("accepted") is not True:
                    self.closed.set()
            except Exception:  # noqa: BLE001
                with self.lock:
                    self.dropped += len(batch)
            finally:
                with self.lock:
                    self.bytes -= size
                batch, size = [], 0

        while not self.closed.is_set() or not self.pending.empty():
            try:
                n, item = self.pending.get(timeout=0.05)
            except queue.Empty:
                if batch:
                    flush()
                continue
            if size + n > MAX_BATCH:
                flush()
            batch.append(item)
            size += n
            if size >= 65536 or len(batch) >= 64:
                flush()
        if batch:
            flush()

    def finish(self):
        self.record("end", {"dropped": self.dropped})
        self.closed.set()
        self.worker.join(timeout=1)


def visible_log(text):
    return not any(
        word in text.lower()
        for word in (
            "reasoning",
            "account/",
            "auth",
            "encrypted_content",
            "encryptedcontent",
            "rawresponseitem",
        )
    )


def logs(server, *, baseline=False):
    """Start after any existing chat logs and track each SQLite file separately."""
    home = getattr(server, "debug_home", None)
    if not server.recorder or not home:
        return
    try:
        for path in Path(home).glob("logs_*.sqlite"):
            if not re.fullmatch(r"logs_[0-9]+\.sqlite", path.name) or path.is_symlink():
                continue
            with contextlib.closing(
                sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.05)
            ) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA trusted_schema=OFF")
                if baseline:
                    server.debug_last[path.name] = db.execute(
                        "SELECT coalesce(max(id),0) FROM logs"
                    ).fetchone()[0]
                    continue
                for index, row in enumerate(
                    db.execute(
                        "SELECT id,ts,ts_nanos,level,target,thread_id,feedback_log_body FROM logs WHERE id>? ORDER BY id LIMIT 4097",
                        (server.debug_last.get(path.name, 0),),
                    )
                ):
                    if index == 4096:
                        server.recorder.record("gap", "Codex log row limit")
                        break
                    server.debug_last[path.name] = row["id"]
                    if visible_log(row["target"] or "") and visible_log(
                        row["feedback_log_body"] or ""
                    ):
                        server.recorder.record("codex_log", dict(row))
    except Exception:  # noqa: BLE001
        if baseline:
            server.debug_home = None
        server.recorder.record("gap", "Codex log store unavailable")


def drain(server, pipe):
    """Keep draining even when the recording ends during a warm conversation."""
    with contextlib.suppress(OSError, ValueError):
        while line := pipe.readline(65536):
            recorder = server.recorder
            if recorder:
                text = line.decode(errors="replace").rstrip()
                if visible_log(text):
                    recorder.record("stderr", text)


@contextlib.contextmanager
def recording(server, config, values=None):
    if not config or not config.get("debug"):
        # Never backfill an unrecorded warm chat from a later operator session.
        if getattr(server, "debug_home", None):
            server.debug_home = None
        yield
        return
    try:
        recorder = Recorder(config, values or {})
    except Exception:  # noqa: BLE001
        yield
        return
    server.recorder = recorder
    try:
        yield
    finally:
        logs(server)
        server.recorder = None
        recorder.finish()
