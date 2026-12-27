"""Account for raw usage, using only the two published 0018 results files."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def totals(path):
    groups = defaultdict(Counter)
    for trial in json.loads(path.read_text())["trials"]:
        if trial["stage"] not in {"B", "C"}:
            continue
        assert trial["passed"]
        for r in trial["usage"]:
            role = "cli" if trial["arm"] == "cli" else r["key"].split("-")[-1]
            if role == "worker" and "steps" in r:
                assert len(r["steps"]) == r["model_steps"]
                actions = {a for step in r["steps"] for a in step["actions"]}
                assert actions <= {"commandExecution", "fileChange"}
            n, first, inputs = r["model_steps"], r["first_input"], r["input_tokens"]
            groups[trial["stage"], role].update(
                trials=1,
                steps=n,
                first=first,
                opening=n * first,
                growth=inputs - n * first,
                output=r["output_tokens"],
                cached=r["cached_input_tokens"],
                fresh=inputs - r["cached_input_tokens"],
                raw=inputs + r["output_tokens"],
                prompt_bytes=r.get("prompt_bytes", 0),
            )
    assert len(groups) == 6 and all(t["trials"] == 4 for t in groups.values())
    return groups


if __name__ == "__main__":
    root = Path(sys.argv[1])
    before = totals(root / "results.json")
    after = totals(root / "integrated/results.json")
    for key in sorted(before):
        a, b = before[key], after[key]
        print(*key)
        for k in a:
            print(f"  {k:14} {a[k]:>9} {b[k]:>9} {b[k] - a[k]:>+9}")
