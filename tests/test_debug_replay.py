"""Offline accounting and display checks for private debug transcripts."""

import contextlib
import io
import unittest

from tools import debug_replay as replay


class DebugReplay(unittest.TestCase):
    def rows(self):
        batch = []

        def record(kind, **data):
            n = len(batch) + 1
            batch.append({"kind": kind, "data": data, "seq": n, "ns": n * 10**9})

        def update(thread, total):
            record(
                "notification",
                method="thread/tokenUsage/updated",
                params={
                    "threadId": thread,
                    "turnId": "v",
                    "tokenUsage": {
                        "total": dict(zip(replay.FIELDS, total, strict=True))
                    },
                },
            )

        record(
            "boundary",
            threadId="active",
            turnId="v",
            previous={"inputTokens": 100, "outputTokens": 10},
        )
        for call in ("a", "b"):
            record(
                "tool",
                threadId="active",
                turnId="v",
                item={
                    "type": "custom_tool_call",
                    "call_id": call,
                    "name": "exec",
                    "input": "text(42)",
                },
            )
        update("other", (80659, 0, 0, 0))
        update("active", (134, 16, 19, 2))
        update("active", (134, 16, 19, 2))
        record(
            "notification",
            method="item/completed",
            params={
                "threadId": "active",
                "turnId": "v",
                "item": {
                    "type": "commandExecution",
                    "exitCode": 1,
                    "aggregatedOutput": "failure\x1b[2J",
                },
            },
        )
        update("active", (140, 18, 23, 2))
        record(
            "receipt",
            input_tokens=40,
            output_tokens=8,
            cached_input_tokens=23,
            reasoning_output_tokens=2,
        )
        record("end", dropped=0)
        return [
            {
                "source": "codex",
                "role": "worker",
                "operation": "op",
                "attempt": "test",
                "batch": batch,
            }
        ]

    def render(self, rows, **kwargs):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            replay.replay(rows, **kwargs)
        return stream.getvalue()

    def test_warm_duplicate_and_interleaved(self):
        text = self.render(self.rows())
        self.assertIn("REPEAT x2", text)
        self.assertIn("FAILED", text)
        self.assertNotIn("\x1b", text)
        self.assertIn("separate stream", text)
        self.assertIn("unchanged usage", text)
        self.assertIn("40 tokens | input 34 (19 cached, 15 fresh)", text)
        self.assertIn("Matches launcher receipt | 48 tokens", text)
        self.assertIn("output 8 (2 reasoning)", text)
        self.assertNotIn("INCOMPLETE", text)

    def test_missing_receipt_gaps_and_scope(self):
        rows = self.rows()
        self.assertNotIn("text(42)", self.render(rows, operation="another"))
        for index in (1, -2, -1):
            rows = self.rows()
            del rows[0]["batch"][index]
            self.assertIn("INCOMPLETE", self.render(rows, full=True))
        rows = self.rows()
        rows[0]["batch"][-2]["data"]["output_tokens"] += 1
        self.assertIn("INCOMPLETE", self.render(rows))
