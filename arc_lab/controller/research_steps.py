"""Bounded, non-authoritative observations for one research turn.

An interval ends at a change in cumulative usage. Tool events within it are
temporal associations only. Do not apportion the same tokens to each action.
"""

import json
from time import monotonic_ns

from .mcp.registry import TOOLS

KEY = "research_steps_v1"
MAX_BYTES = 32 * 1024
MAX_STEPS = 128
MAX_ITEMS = 256
MAX_STREAMS = 8
FIELDS = (
    "input_tokens",
    "output_tokens",
    "cached_input_tokens",
    "reasoning_output_tokens",
)
COUNTERS = ("inputTokens", "outputTokens", "cachedInputTokens", "reasoningOutputTokens")
KINDS = {
    "commandExecution",
    "fileChange",
    "webSearch",
    "contextCompaction",
    "agentMessage",
}


class Steps:
    def __init__(self, previous):
        self.start = monotonic_ns()
        self.last = tuple(previous.get(k, 0) for k in COUNTERS)
        self.total = [0] * 4
        self.rows = []
        self.items = {}
        self.open = set()
        self.events = []
        self.omitted = 0
        self.lost = 0
        self.invalid = False
        self.streams = {}
        self.dropped = 0

    def outside(self, method, params, owner):
        """Count interleaving during a reply. Never advance the receipt or record IDs."""
        try:
            usage = method == "thread/tokenUsage/updated"
            if not usage and not (
                method == "item/completed" and params["item"]["type"] == "mcpToolCall"
            ):
                return
            key = (params["threadId"], params["turnId"])
            if not all(isinstance(v, str) and 0 < len(v) <= 256 for v in key):
                raise ValueError
            if key not in self.streams and len(self.streams) >= MAX_STREAMS:
                raise ValueError
            if usage:
                total = params["tokenUsage"]["total"]
                values = (total["inputTokens"], total["outputTokens"])
                if not all(type(n) is int and 0 <= n < 2**63 for n in values):
                    raise ValueError
            stream = self.streams.setdefault(
                key,
                {
                    "scope": "other_turn" if key[0] == owner else "other_thread",
                    "updates": 0,
                    "peak_raw": 0,
                    "mcp_completed": 0,
                },
            )
            if usage:
                stream["updates"] += 1
                stream["peak_raw"] = max(stream["peak_raw"], sum(values))
            else:
                stream["mcp_completed"] += 1
        except Exception:  # noqa: BLE001 - auxiliary events cannot affect an active receipt
            self.dropped += 1

    def observe(self, method, params):
        if self.invalid:
            return
        try:
            if method == "thread/tokenUsage/updated":
                self.boundary(params["tokenUsage"]["total"])
            elif method in ("item/started", "item/completed"):
                self.item(params["item"], method == "item/started")
            elif method == "error":
                self.mark(
                    0, "retry" if params.get("willRetry") is True else "error", ""
                )
        except Exception:  # noqa: BLE001 - diagnostics must never invalidate a receipt
            self.invalid = True

    def milliseconds(self):
        return (monotonic_ns() - self.start) // 1_000_000

    def mark(self, local, kind, phase):
        if len(self.events) < 32:
            self.events.append([local, kind, phase, self.milliseconds()])
        else:
            self.lost += 1

    def item(self, item, started):
        kind = item["type"]
        if kind == "mcpToolCall":
            name = item.get("tool")
            kind = name if name in TOOLS else "mcp"
        elif kind not in KINDS:
            return
        key = item.get("id")
        if not isinstance(key, str) or not 0 < len(key) <= 256:
            self.lost += 1
            return
        if key not in self.items:
            if len(self.items) >= MAX_ITEMS:
                self.lost += 1
                return
            self.items[key] = (len(self.items) + 1, 0)
        local, seen = self.items[key]
        bit = 1 if started else 2
        if seen & bit:
            return
        self.items[key] = (local, seen | bit)
        if started:
            phase = "late_start" if seen else "start"
            if kind == "commandExecution" and not seen:
                self.open.add(local)
        else:
            self.open.discard(local)
            phase = "finish" if seen else "unmatched_finish"
            if item.get("status") in ("failed", "declined") or item.get(
                "exitCode"
            ) not in (None, 0):
                phase += "_failed"
            if kind == "agentMessage" and item.get("phase") in (
                "commentary",
                "final_answer",
            ):
                phase = item["phase"]
        self.mark(local, kind, phase)

    def boundary(self, usage):
        values = tuple(usage[k] for k in COUNTERS)
        if not all(type(n) is int and 0 <= n < 2**63 for n in values):
            raise ValueError("Invalid counters")
        if values == self.last:
            return
        delta = [n - p for n, p in zip(values, self.last)]
        if min(delta) < 0 or delta[2] > delta[0] or delta[3] > delta[1]:
            raise ValueError("Inconsistent delta")
        self.last = values
        self.total = [a + b for a, b in zip(self.total, delta)]
        if len(self.rows) < MAX_STEPS:
            self.rows.append(
                {
                    "ms": self.milliseconds(),
                    "tokens": delta,
                    "open_commands": len(self.open),
                    "events": self.events,
                }
            )
        else:
            self.omitted += 1
        self.events = []

    def finish(self, usage):
        try:
            if self.invalid or self.total != [usage[k] for k in FIELDS]:
                return {"complete": False, "invalid": True}
            result = {
                "steps": self.rows,
                "total": self.total,
                "outside": {
                    "streams": list(self.streams.values()),
                    "dropped": self.dropped,
                },
                "trailing": self.events,
                "omitted": self.omitted,
                "dropped_events": self.lost,
                "complete": not (self.lost or self.omitted),
            }
            while len(json.dumps(result, separators=(",", ":")).encode()) > MAX_BYTES:
                if not self.rows:
                    return {"complete": False, "invalid": True}
                result["complete"] = False
                result["omitted"] += len(self.rows) - len(self.rows) // 2
                self.rows = self.rows[: len(self.rows) // 2]
                result["steps"] = self.rows
            return result
        except Exception:  # noqa: BLE001 - diagnostics must never invalidate a receipt
            return {"complete": False, "invalid": True}


def without_steps(record):
    """Keep optional observations in the receipt, out of evidence and projections."""
    stats = record.get("telemetry")
    if isinstance(stats, dict) and KEY in stats:
        return dict(record, telemetry={k: v for k, v in stats.items() if k != KEY})
    return record
