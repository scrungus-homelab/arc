#!/usr/bin/env python3
"""Read a private ARC debug archive offline. Output is sensitive."""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime

FIELDS = ("inputTokens", "outputTokens", "cachedInputTokens", "reasoningOutputTokens")
RECEIPT = (
    "input_tokens",
    "output_tokens",
    "cached_input_tokens",
    "reasoning_output_tokens",
)


def display(value, full=False):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    # Tool output is untrusted terminal input, including when replayed offline.
    text = "".join(c if c.isprintable() else repr(c)[1:-1] for c in text)
    return text if full or len(text) <= 240 else text[:240] + "…"


def tokens(values):
    inp, out, cached, reasoning = values
    return (
        f"{inp + out:,} tokens | input {inp:,} ({cached:,} cached, "
        f"{inp - cached:,} fresh) | output {out:,} ({reasoning:,} reasoning)"
    )


def stamp(ns):
    return datetime.fromtimestamp(ns / 1e9, tz=UTC).strftime("%H:%M:%S.%f")[:-3]


class Turn:
    def __init__(self, row, full):
        self.name = f"{row['role']} {row['operation']} {row.get('attempt', '')}".strip()
        self.short = f"{row['role']} {row['operation'][:8]}"
        self.full = full
        self.owner = self.last = self.receipt = self.last_ns = None
        self.seq = self.gaps = self.repeats = self.failures = 0
        self.ended = False
        self.calls = Counter()
        self.activity = []
        self.open = {}
        self.peak = None
        self.spent = (0, 0, 0, 0)

    def usage(self, ns, params):
        total = params["tokenUsage"]["total"]
        current = tuple(total[k] for k in FIELDS)
        if current == self.last:
            return "unchanged usage"
        delta = tuple(a - b for a, b in zip(current, self.last, strict=True))
        if min(delta) < 0 or delta[2] > delta[0] or delta[3] > delta[1]:
            self.gaps += 1
            return "GAP inconsistent counters"
        duration = (ns - self.last_ns) / 1e9
        self.last, self.last_ns = current, ns
        self.spent = tuple(a + b for a, b in zip(self.spent, delta, strict=True))
        labels = list(dict.fromkeys([*self.activity, *self.open.values()]))
        self.activity.clear()
        context = ", ".join(labels) or "no visible action"
        line = f"{tokens(delta)} in {duration:.2f}s | {context}"
        raw = delta[0] + delta[1]
        if self.peak is None or raw > self.peak[0]:
            self.peak = (raw, stamp(ns), line)
        return line

    def action(self, label, args):
        key = hashlib.sha256(
            json.dumps([label, args], sort_keys=True).encode()
        ).digest()
        self.calls[key] += 1
        if self.calls[key] > 1:
            self.repeats += 1
            return f"REPEAT x{self.calls[key]} "
        return ""

    def event(self, event):
        ns, kind, data = event["ns"], event["kind"], event["data"]
        if event["seq"] != self.seq + 1:
            self.gaps += 1
        self.seq = event["seq"]
        if kind == "boundary":
            self.owner = (data["threadId"], data["turnId"])
            self.last = tuple(data["previous"].get(k, 0) for k in FIELDS)
            self.last_ns = ns
            return "active " + display(data, True)
        if kind == "request" and not self.full:
            if data.get("method") == "turn/start":
                return "prompt " + display(
                    [x.get("text", "[attachment]") for x in data["params"]["input"]]
                )
            if data.get("method") == "thread/start":
                return ""
        if kind == "receipt":
            self.receipt = tuple(data[k] for k in RECEIPT)
            return "launcher receipt " + tokens(self.receipt)
        if kind == "end":
            self.ended = True
            self.gaps += data["dropped"]
        if kind == "gap":
            self.gaps += 1
        if kind not in ("notification", "tool"):
            return f"{kind} {display(data, self.full)}"
        method = data.get("method", kind)
        params = data.get("params", data)
        turn = params.get("turnId") or params.get("turn", {}).get("id")
        key = (params.get("threadId"), turn)
        if key != self.owner and (turn or method == "thread/tokenUsage/updated"):
            # Never assign another turn's cumulative total to the active reply.
            return f"separate stream {method} {display(params, self.full)}"
        if method == "thread/tokenUsage/updated":
            return self.usage(ns, params)
        if not self.full and method in ("thread/status/changed", "turn/started"):
            return ""
        if method == "turn/completed" and not self.full:
            t = params["turn"]
            return (
                "turn "
                + str(t.get("status"))
                + (" " + display(t["error"]) if t.get("error") else "")
            )
        if method in ("error", "warning"):
            self.activity.append(method)
            self.failures += method == "error"
        if method == "tool":
            item = params["item"]
            label = item.get("name") or item["type"]
            result = item["type"].endswith("_output")
            repeat = (
                ""
                if result
                else self.action(
                    label, [item.get(k) for k in ("input", "arguments", "action")]
                )
            )
            if not result:
                self.activity.append(label)
            if self.full:
                return f"{repeat}{label} {display(item, True)}"
            call = item.get("call_id", item.get("id", ""))
            if result:
                output = item.get("output")
                if isinstance(output, list):
                    output = " ".join(
                        x.get("text", "[non-text]") if isinstance(x, dict) else str(x)
                        for x in output
                    )
                return f"result {call} {display(output)}"
            detail = item.get("input", item.get("arguments", item.get("action")))
            return f"{repeat}call {call} {label} {display(detail)}"
        if method in ("item/started", "item/completed"):
            item = params["item"]
            if not isinstance(item, dict):
                return ""
            name = item.get("type", "item")
            label = item.get("tool") or name
            start = method == "item/started"
            if name == "summary":
                return (
                    ""
                    if start
                    else "CLI summary " + display(item["summary"], self.full)
                )
            if name == "agentMessage" and not start:
                self.activity.append("message")
                return "assistant " + display(item.get("text", ""), self.full)
            if name in ("agentMessage", "userMessage"):
                return ""
            flag = ""
            if name in ("commandExecution", "mcpToolCall"):
                if start:
                    self.open[item.get("id")] = label
                    flag = self.action(
                        name,
                        [
                            label,
                            item.get("command"),
                            item.get("cwd"),
                            item.get("arguments"),
                        ],
                    )
                else:
                    self.open.pop(item.get("id"), None)
            if item.get("exitCode") not in (None, 0) or item.get("status") in (
                "failed",
                "declined",
            ):
                self.failures += 1
                flag += "FAILED "
            self.activity.append(label)
            if not self.full and name == "commandExecution":
                detail = (
                    item.get("command")
                    if start
                    else {
                        k: item.get(k)
                        for k in ("exitCode", "durationMs", "aggregatedOutput")
                    }
                )
            else:
                detail = item
            return f"{flag}{'start' if start else 'finish'} {label} {display(detail, self.full)}"
        return f"{method} {display(params, self.full)}"

    def report(self):
        print("\n" + display(self.name))
        print(
            f"  {self.repeats} repeated calls, {self.failures} failure signals, {self.gaps} gap signals"
        )
        if self.peak:
            print(
                f"  Largest observed interval at {self.peak[1]} UTC | {display(self.peak[2], True)}"
            )
        if (
            self.receipt is None
            or self.receipt != self.spent
            or self.gaps
            or not self.ended
        ):
            print("  INCOMPLETE | check gaps, end marker and launcher receipt")
        else:
            print("  Matches launcher receipt | " + tokens(self.spent))


def replay(rows, *, operation=None, full=False, logs=False):
    turns = {}
    for row in rows:
        source = row["source"]
        if operation and row.get("operation") != operation and source != "debug":
            continue
        if source == "codex":
            key = row["operation"], row.get("attempt")
            if key not in turns:
                turns[key] = Turn(row, full)
            turn = turns[key]
            for e in row["batch"]:
                line = turn.event(e)
                if line:
                    print(stamp(e["ns"]), display(turn.short), display(line, True))
        elif source in ("debug", "mcp") or logs:
            print(stamp(row.get("recorded_ns", 0)), display(row, full))
    if not turns:
        print("No matching Codex events")
    for turn in turns.values():
        turn.report()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    parser.add_argument("--operation", help="exact operation ID, omits workspace logs")
    parser.add_argument(
        "--full",
        action="store_true",
        help="expand prompts, tool arguments, outputs and messages",
    )
    parser.add_argument(
        "--logs", action="store_true", help="include pod and container events"
    )
    args = parser.parse_args()
    try:
        with gzip.open(args.archive, "rt") as stream:
            replay(
                map(json.loads, stream),
                operation=args.operation,
                full=args.full,
                logs=args.logs,
            )
    except (
        EOFError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
    ):
        raise SystemExit(
            "Incomplete or invalid archive. Do not infer totals from partial data."
        ) from None


if __name__ == "__main__":
    main()
