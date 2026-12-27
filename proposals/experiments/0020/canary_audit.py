"""Reconcile pair 31 observations offline. Emit counts only, no prompt or tool bodies."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def inspect(directory):
    from arc_lab.controller.research_usage import intervals

    raw, duration = Counter(), Counter()
    activity, elapsed = Counter(), Counter()
    wall = 0
    meter = defaultdict(list)
    for line in (directory / "meter").read_text().splitlines():
        key, total = line.split()
        meter[key].append(int(total))
    adapter = defaultdict(Counter)
    key = None
    for line in (directory / "arc.log").read_text().splitlines():
        if line.startswith("observe "):
            key = line.split()[1]
        if line.startswith("MCP "):
            adapter[key][line.split()[1]] += 1
    received = 0
    for key, readings in meter.items():
        f = directory / (key + ".jsonl")
        trace = json.loads(f.read_text().splitlines()[0]).get("research_steps_v1")
        if not trace:
            assert not (directory / (key + ".receipt")).exists()
            print(key, "no terminal receipt, last meter", readings[-1])
            continue
        assert (
            trace["complete"] and not trace["omitted"] and not trace["dropped_events"]
        )
        total = 0
        matched = set()
        assignment = None
        tools = Counter()
        failed = Counter()
        for i, step in enumerate(trace["steps"], 1):
            total += sum(step["tokens"][:2])
            matched.add(total)
            for _, name, phase, _ in step["events"]:
                if phase == "finish_failed":
                    failed[name] += 1
                if phase.startswith("finish") and "." in name:
                    tools[name] += 1
                if name == "investigations.create" and phase == "finish":
                    assignment = i
        receipt = json.loads((directory / (key + ".receipt")).read_text())
        assert total == receipt["input_tokens"] + receipt["output_tokens"]
        received += total
        view = intervals(dict(receipt, tokens=total))
        assert view["coverage"] == "complete"
        wall += receipt["wall_ms"]
        raw.update(view["raw_tokens"])
        duration.update(view["elapsed_ms"])
        print("wall ms", receipt["wall_ms"], "commands ms", view["observed_command_ms"])
        for step in view["timeline"]:
            kinds = step["events"]
            if "commandExecution" in kinds:
                observed = "shell"
            elif not kinds:
                observed = "none"
            elif kinds == ["agentMessage"]:
                observed = "message only"
            else:
                observed = "other"
            activity[observed] += step["raw_tokens"]
            elapsed[observed] += step["ms"]
        unmatched = [v for v in readings if v not in matched]
        assert matched.issubset(readings)
        print(
            key,
            len(matched),
            "steps",
            total,
            "raw",
            len(unmatched),
            "unmatched updates",
            max(unmatched, default=0),
            "peak",
        )
        print(
            "failures",
            dict(failed),
            "controller only",
            dict(adapter[key] - tools),
            "trace only",
            dict(tools - adapter[key]),
        )
        if assignment:
            tail = trace["steps"][assignment:]
            print("after create ms", sum(t["ms"] for t in view["timeline"][assignment:]))
            print(
                "after create",
                len(tail),
                "steps",
                sum(sum(t["tokens"][:2]) for t in tail),
                "raw",
                sum(t["tokens"][2] for t in tail),
                "cached",
            )
    assert sum(raw.values()) == received == sum(activity.values())
    assert sum(duration.values()) == sum(elapsed.values())
    print("settled", received, "wall ms", wall)
    print("purpose", dict(raw), dict(duration))
    print("observed", dict(activity), dict(elapsed))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    inspect(Path(sys.argv[1]))
