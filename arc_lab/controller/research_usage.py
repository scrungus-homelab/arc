"""Read-only operator report. Run with python -m arc_lab.controller.research_usage CAMPAIGN."""

import argparse
import json
from collections import Counter, defaultdict

from .mcp.registry import TOOLS
from .research_steps import (
    COUNTERS,
    FIELDS,
    KEY,
    KINDS,
    MAX_BYTES,
    MAX_ITEMS,
    MAX_STEPS,
    MAX_STREAMS,
)


def category(kind):
    if kind in ("tools.search", "agents.list", "campaign.capacity"):
        return "administration"
    if kind in (
        "goals.review",
        "methodology.commission",
        "knowledge.review",
        "upstream.recommend",
    ):
        return "strategy"
    if kind.startswith("investigations.") or kind == "campaign.update_briefing":
        return "coordination"
    if kind in ("fileChange", "webSearch") or kind.startswith(
        ("research.get_", "research.compare_", "repository.")
    ):
        return "research"
    return "unclassified"


def counters(values):
    return (
        isinstance(values, list)
        and len(values) == len(COUNTERS)
        and all(type(v) is int and 0 <= v < 2**63 for v in values)
        and values[2] <= values[0]
        and values[3] <= values[1]
    )


def outside(trace):
    """Only expose numeric diagnostics and bounded labels. Old receipts have no monitor."""
    data = trace.get("outside")
    if not isinstance(data, dict) or set(data) != {"streams", "dropped"}:
        return None
    streams = data["streams"]
    if (
        not isinstance(streams, list)
        or len(streams) > MAX_STREAMS
        or type(data["dropped"]) is not int
        or data["dropped"] < 0
    ):
        return None
    for s in streams:
        if (
            not isinstance(s, dict)
            or set(s) != {"scope", "updates", "peak_raw", "mcp_completed"}
            or s["scope"] not in ("other_thread", "other_turn")
            or any(
                type(s[k]) is not int or not 0 <= s[k] < 2**64
                for k in ("updates", "peak_raw", "mcp_completed")
            )
        ):
            return None
    return data


def intervals(row):
    """Reconcile against the receipt first. Reject the entire attribution on mismatch."""
    expected = [row.get(k) for k in FIELDS]
    trace = (
        (row.get("telemetry") or {}).get(KEY)
        if isinstance(row.get("telemetry"), dict)
        else None
    )
    unavailable = {
        "coverage": "unavailable",
        "raw_tokens": {"unclassified": row.get("tokens")},
    }
    if trace is None:
        return unavailable
    try:
        if (
            not counters(expected)
            or sum(expected[:2]) != row["tokens"]
            or trace["total"] != expected
            or len(trace["steps"]) > MAX_STEPS
            or len(json.dumps(trace, separators=(",", ":"))) > MAX_BYTES
        ):
            raise ValueError
        remaining = expected
        usage, steps, elapsed = Counter(), Counter(), Counter()
        timeline = []
        last = 0
        active_ms = 0
        running = set()
        for step in trace["steps"]:
            values = step["tokens"]
            if not counters(values) or len(step["events"]) > 32:
                raise ValueError
            remaining = [a - b for a, b in zip(remaining, values)]
            kinds = set()
            start = last
            events = {"commandExecution"} if running else set()
            failed = []
            completed = []
            for local, kind, phase, ms in step["events"]:
                if (
                    type(local) is not int
                    or not 0 <= local <= MAX_ITEMS
                    or type(ms) is not int
                    or not last <= ms <= step["ms"]
                    or not isinstance(kind, str)
                    or not isinstance(phase, str)
                ):
                    raise ValueError
                if running:
                    active_ms += ms - last
                last = ms
                if kind == "commandExecution":
                    if phase == "start":
                        running.add(local)
                    elif phase.startswith("finish"):
                        running.discard(local)
                if (
                    kind not in TOOLS
                    and kind not in KINDS
                    and kind not in ("error", "retry", "mcp")
                ):
                    kind = "unknown"
                events.add(kind)
                if phase.endswith("_failed"):
                    failed.append(kind)
                elif phase in ("finish", "unmatched_finish"):
                    completed.append(kind)
                kinds.add(category(kind))
            if (
                type(step["ms"]) is not int
                or last > step["ms"]
                or len(running) != step["open_commands"]
            ):
                raise ValueError
            if running:
                active_ms += step["ms"] - last
                kinds.add("unclassified")
            last = step["ms"]
            label = "mixed" if len(kinds) > 1 else next(iter(kinds), "unclassified")
            steps[label] += 1
            usage[label] += sum(values[:2])
            elapsed[label] += last - start
            timeline.append(
                {
                    "ms": last - start,
                    "raw_tokens": sum(values[:2]),
                    "cached_input": values[2],
                    "category": label,
                    "events": sorted(events),
                    "failed": failed,
                    "completed": completed,
                }
            )
        omitted = trace["omitted"]
        if (
            not counters(remaining)
            or type(omitted) is not int
            or omitted < 0
            or (not omitted and any(remaining))
            or trace["dropped_events"] != 0
            or trace["complete"] is not (omitted == 0)
        ):
            raise ValueError
        usage["unclassified"] += sum(remaining[:2])
        steps["unclassified"] += omitted
        return {
            "coverage": "partial" if omitted else "complete",
            "steps": steps,
            "timeline": timeline,
            "elapsed_ms": elapsed,
            "outside": outside(trace),
            "raw_tokens": usage,
            "observed_command_ms": active_ms,
            "omitted": omitted,
        }
    except (KeyError, TypeError, ValueError, RecursionError):
        return dict(unavailable, coverage="invalid_or_incomplete")


def report(db, campaign):
    turns = []
    seen = defaultdict(set)
    for row in db.execute(
        """SELECT i.*, w.spec->'research_admission' AS admission, w.state AS work_state, w.spec#>>'{snapshot,base}' AS base,
        w.spec->>'methodology' AS methodology, c.wall_ms,
        ARRAY(SELECT m.tool FROM arc_workspace s JOIN arc_mcp_call m USING(attempt)
          WHERE s.operation=i.operation AND s.role=CASE WHEN i.role='analist' THEN 'worker' ELSE i.role END
          ORDER BY m.ordinal) AS calls,
        ARRAY(SELECT DISTINCT ref FROM arc_workspace s JOIN arc_mcp_call m USING(attempt)
          CROSS JOIN LATERAL unnest(m.reference_ids) ref
          WHERE s.operation=i.operation AND s.role=CASE WHEN i.role='analist' THEN 'worker' ELSE i.role END
          AND NOT m.failed AND m.tool IN ('research.get_node','research.get_evidence','research.get_implementation')) AS refs
        FROM arc_invocation i JOIN arc_work w USING(operation)
        LEFT JOIN arc_compute c ON c.operation=i.operation AND c.role=i.role
        WHERE i.campaign=%s ORDER BY i.updated,i.operation,i.role""",
        (campaign,),
    ):
        repeated = []
        for ref in row["refs"]:
            if not row["base"]:
                continue
            roles = seen[row["base"], ref]
            if roles - {row["role"]}:
                repeated.append(ref)
            roles.add(row["role"])
        admission = row["admission"]
        # A collected planner may hand off inside the same operation. Use
        # the pinned turn assignment, never today's queue or cursor.
        if (
            admission
            and row["role"] != "mastermind"
            and "investigation" not in admission
        ):
            admission = {
                "reason": "handoff",
                "parent": str(row["operation"]),
                "investigation": row["investigation"],
                "purpose": row["methodology"] or "worker",
            }
        turns.append(
            dict(
                operation=str(row["operation"]),
                role=row["role"],
                state=row["state"],
                work_state=row["work_state"],
                wall_ms=row["wall_ms"],
                controller_calls=Counter(row["calls"]),
                admission=admission,
                repeated_references=sorted(repeated),
                verification=(admission or {}).get("purpose")
                in ("replication", "analist"),
                **intervals(row),
            )
        )
    return {"poll_coverage": "unavailable", "turns": turns}


if __name__ == "__main__":
    from .storage import connect

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign")
    with connect() as db:
        print(json.dumps(report(db, parser.parse_args().campaign), indent=2))
