import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from arc_lab.controller import mounted, research_usage, session
from arc_lab.controller import research_steps as trace


class ResearchSteps(unittest.TestCase):
    def setUp(self):
        self.steps = trace.Steps({})
        self.usage = {}

    def boundary(self, n):
        totals = [20 * n, 5 * n, 10 * n, n]
        self.usage = dict(zip(trace.FIELDS, totals))
        self.steps.observe(
            "thread/tokenUsage/updated",
            {"tokenUsage": {"total": dict(zip(trace.COUNTERS, totals))}},
        )

    def item(self, kind="commandExecution", key="secret", phase="started", **extra):
        self.steps.observe(
            "item/" + phase,
            {"item": dict(type=kind, id=key, command="secret", **extra)},
        )

    def row(self):
        stats = session.telemetry(
            [{"type": "thread.started", trace.KEY: self.steps.finish(self.usage)}],
            None,
            None,
        )
        return dict(
            self.usage,
            telemetry=stats,
            tokens=self.usage["input_tokens"] + self.usage["output_tokens"],
        )

    def test_spanning_duplicate_retry_and_mixed(self):
        self.item()
        self.item()
        self.boundary(1)
        self.boundary(1)
        self.boundary(2)
        self.item(phase="completed", exitCode=1)
        self.steps.observe("error", {"willRetry": True, "error": "secret"})
        self.item("mcpToolCall", "second", tool="campaign.capacity")
        self.boundary(3)
        row = self.row()
        self.assertNotIn("secret", json.dumps(row))
        steps = row["telemetry"][trace.KEY]["steps"]
        self.assertEqual([r["open_commands"] for r in steps], [1, 1, 0])
        self.assertEqual(len(steps[0]["events"]), 1)
        self.assertEqual(
            steps[-1]["events"][0][:3], [1, "commandExecution", "finish_failed"]
        )
        self.assertEqual(
            research_usage.intervals(row)["raw_tokens"],
            {"unclassified": 50, "mixed": 25},
        )

    def test_typed_activity_and_unknowns(self):
        for i, tool in enumerate(
            [
                "agents.list",
                "investigations.create",
                "goals.review",
                "repository.read",
                "secret",
            ],
            1,
        ):
            self.item("mcpToolCall", str(i), tool=tool)
            self.boundary(i)
        row = self.row()
        self.assertNotIn("secret", json.dumps(row))
        self.assertEqual(
            research_usage.intervals(row)["steps"],
            {
                "administration": 1,
                "coordination": 1,
                "strategy": 1,
                "research": 1,
                "unclassified": 1,
            },
        )
        row["telemetry"][trace.KEY]["steps"][0]["tokens"][0] = 99
        self.assertEqual(
            research_usage.intervals(row)["raw_tokens"], {"unclassified": 125}
        )
        self.assertEqual(
            research_usage.intervals(trace.without_steps(row))["coverage"],
            "unavailable",
        )

    def test_observed_activity_is_separate_from_intent(self):
        with patch.object(
            self.steps, "milliseconds", side_effect=[10, 20, 35, 40, 50, 70]
        ):
            self.boundary(1)
            self.item()
            self.boundary(2)
            self.item(phase="completed")
            self.item(
                "mcpToolCall",
                "read",
                "completed",
                tool="repository.read",
                status="failed",
            )
            self.boundary(3)
        report = research_usage.intervals(self.row())
        self.assertEqual(report["observed_command_ms"], 20)
        self.assertEqual(report["elapsed_ms"], {"unclassified": 35, "mixed": 35})
        self.assertEqual(
            [r["events"] for r in report["timeline"]],
            [[], ["commandExecution"], ["commandExecution", "repository.read"]],
        )
        self.assertEqual(report["timeline"][-1]["failed"], ["repository.read"])
        self.assertEqual(report["timeline"][-1]["completed"], ["commandExecution"])
        self.assertEqual(sum(s["raw_tokens"] for s in report["timeline"]), 75)
        self.assertEqual(sum(s["ms"] for s in report["timeline"]), 70)
        self.assertEqual(report["outside"], {"streams": [], "dropped": 0})
        historical = self.row()
        historical["telemetry"][trace.KEY].pop("outside")
        self.assertIsNone(research_usage.intervals(historical)["outside"])

    def test_outside_is_bounded_and_never_credited(self):
        for i in range(100):
            self.steps.outside(
                "thread/tokenUsage/updated",
                {
                    "threadId": f"secret{i}",
                    "turnId": "secret",
                    "tokenUsage": {"total": {"inputTokens": 999, "outputTokens": 1}},
                },
                "owner",
            )
        self.steps.outside("thread/tokenUsage/updated", {"threadId": []}, "owner")
        self.boundary(1)
        report = research_usage.intervals(self.row())
        self.assertEqual(sum(report["raw_tokens"].values()), 25)
        self.assertEqual(len(report["outside"]["streams"]), trace.MAX_STREAMS)
        self.assertEqual(report["outside"]["dropped"], 101 - trace.MAX_STREAMS)
        self.assertNotIn("secret", json.dumps(report))

    def test_overflow_and_invalid(self):
        for i in range(1, 201):
            self.item("mcpToolCall", str(i), tool="agents.list")
            self.boundary(i)
        row = self.row()
        self.assertLessEqual(
            len(json.dumps(row["telemetry"][trace.KEY], separators=(",", ":"))),
            trace.MAX_BYTES,
        )
        result = research_usage.intervals(row)
        self.assertEqual(result["coverage"], "partial")
        self.assertEqual(sum(result["raw_tokens"].values()), 5000)
        self.boundary(1)
        self.assertTrue(self.steps.finish(self.usage)["invalid"])

    def test_optional_detail_drops_first(self):
        self.boundary(1)
        row = self.row()
        plain = trace.without_steps(row)
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(mounted, "OUTPUT", Path(tmp)),
            patch.object(mounted, "MAX_OUTPUT", len(mounted.ws.encode(plain))),
        ):
            mounted.write("fixture", row)
            self.assertEqual(json.loads((Path(tmp) / "result").read_text()), plain)

    def test_collection_preserves_rpc_and_receipt_across_foreign_events(self):
        from arc_lab.controller.codex_server import Server

        def event(method, **params):
            return {
                "method": method,
                "params": {"threadId": "a", "turnId": "b"} | params,
            }

        command = {"type": "commandExecution", "id": "one"}
        total = dict(zip(trace.COUNTERS, [20, 5, 10, 1]))
        stream = [
            event("item/started", threadId="foreign", item=command),
            event(
                "thread/tokenUsage/updated",
                threadId="foreign",
                tokenUsage={"total": total},
            ),
            event(
                "thread/tokenUsage/updated",
                threadId="foreign",
                tokenUsage={"total": total},
            ),
            event(
                "item/completed",
                threadId="foreign",
                item={"type": "mcpToolCall", "id": "secret"},
            ),
            event(
                "thread/tokenUsage/updated", turnId="old", tokenUsage={"total": total}
            ),
            event("item/started", turnId="foreign", item=command),
            event("item/started", item=command),
            event("item/started", item=dict(command, id="two")),
            event("error", willRetry=True, error="retry"),
            event("thread/tokenUsage/updated", tokenUsage={"total": total}),
            event(
                "thread/tokenUsage/updated",
                threadId="foreign",
                tokenUsage={"total": dict(total, inputTokens=80654)},
            ),
            event("item/completed", item=command),
            event("item/completed", item=dict(command, id="two")),
            event(
                "item/completed",
                item={"type": "agentMessage", "id": "msg", "text": "ok"},
            ),
            event("turn/completed", turn={"id": "b", "status": "completed"}),
        ]

        def run(collector):
            server = Server()
            server.thread = "a"
            server.deadline = float("inf")
            server.steps = collector
            with (
                patch.object(server, "_rpc", return_value={"turn": {"id": "b"}}) as rpc,
                patch.object(server, "_receive", side_effect=stream),
            ):
                reply = server._reply("same question")
            return reply, rpc.call_args, server.activity, server.reconnects

        expected = run(None)
        self.assertEqual(run(self.steps), expected)
        result = self.steps.finish(expected[0]["usage"])
        self.assertTrue(result["complete"])
        self.assertEqual(result["steps"][0]["open_commands"], 2)
        self.assertEqual(len(result["steps"][0]["events"]), 3)
        self.assertEqual(len(result["trailing"]), 3)
        self.assertEqual(result["total"], [20, 5, 10, 1])
        self.assertEqual(
            result["outside"]["streams"],
            [
                {
                    "scope": "other_thread",
                    "updates": 3,
                    "peak_raw": 80659,
                    "mcp_completed": 1,
                },
                {
                    "scope": "other_turn",
                    "updates": 1,
                    "peak_raw": 25,
                    "mcp_completed": 0,
                },
            ],
        )
        self.assertNotIn("foreign", json.dumps(result))
        self.assertNotIn("secret", json.dumps(result))
        broken = trace.Steps({})
        with patch.object(broken, "boundary", side_effect=RuntimeError):
            self.assertEqual(run(broken), expected)
        self.assertTrue(broken.finish(expected[0]["usage"])["invalid"])
