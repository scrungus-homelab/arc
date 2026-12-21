"""Check a private synthetic shell transcript offline. Never launch or retry a turn."""

import json
import re
import sys
from pathlib import Path

from ..token_usage import counts, exec_receipt

COMMAND = "/usr/bin/bash -lc 'cat /work/challenge.txt'"


def verify(events, challenge, exit_code):
    """Keep accounting separate from tool success. Return only redacted fields."""
    receipt = exec_receipt(events, successful_exit=exit_code == 0)
    totals = counts(receipt.get("usage"))
    report = {"passed": False, "usage": None}
    if not totals:
        return report
    report["usage"] = dict(zip(("input_tokens", "output_tokens"), totals))
    if exit_code or not re.fullmatch("[0-9a-f]{32}", challenge):
        return report
    kinds = [event.get("type") for event in events]
    if (kinds[:2] != ["thread.started", "turn.started"]
            or kinds[-1] != "turn.completed" or not receipt.get("thread")):
        return report
    started = []
    completed = []
    reply = None
    for event in events[2:-1]:
        kind = event.get("type")
        item = event.get("item")
        if kind not in ("item.started", "item.completed") or not isinstance(item, dict):
            return report
        if item.get("type") == "command_execution":
            if item.get("command") != COMMAND or not item.get("id"):
                return report
            if kind == "item.started":
                started.append(item["id"])
            elif (started == [item["id"]] and item.get("status") == "completed"
                  and type(item.get("exit_code")) is int and item["exit_code"] == 0
                  and item.get("aggregated_output") in (challenge, challenge + "\n")):
                completed.append(item["id"])
            else:
                return report
        elif item.get("type") == "agent_message":
            if kind == "item.completed" and completed:
                reply = item.get("text")
        else:
            return report
    report["passed"] = (len(started) == 1 and completed == started
                        and isinstance(reply, str) and reply.strip() == challenge)
    return report


def main(directory):
    try:
        events = [json.loads(line) for line in (directory / "events").read_bytes().splitlines()]
        result = verify(events, (directory / "challenge").read_text().strip(),
                        int((directory / "exit").read_text()))
    except (OSError, ValueError, RecursionError):
        result = {"passed": False, "usage": None}
    print(json.dumps(result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
