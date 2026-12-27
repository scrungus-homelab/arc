"""Portable harness for the offline validation container and mounted grade job only."""

import contextlib
import json
import os


def run(source, baseline, candidate):
    # Runs only inside the disposable evaluator. Never import a candidate module.
    namespace = {"__name__": "reviewed_evaluator"}
    with (
        open(os.devnull, "w") as sink,
        contextlib.redirect_stdout(sink),
        contextlib.redirect_stderr(sink),
    ):
        # The offline container is the isolation boundary. The source is the reviewed grader.
        exec(compile(source, "evaluator.py", "exec"), namespace)  # noqa: S102
        result = namespace["evaluate"](baseline, candidate)
    if (
        type(result) is not dict
        or set(result) != {"verdict", "evidence"}
        or result["verdict"] not in ("passed", "failed", "measured")
        or type(result["evidence"]) is not dict
        or not result["evidence"]
        or len(json.dumps(result, allow_nan=False)) > 8192
    ):
        raise ValueError("Invalid evaluator result")
    return result


if __name__ == "__main__":
    with open("input.json") as stream:
        spec = json.load(stream)
    outcomes = []
    for case in spec["cases"]:
        try:
            outcomes.append(
                run(spec["source"], case["baseline"], case["candidate"])["verdict"]
            )
        except Exception:  # noqa: BLE001 - never relay program diagnostics to the controller
            outcomes.append("error")
    print(json.dumps(outcomes))
