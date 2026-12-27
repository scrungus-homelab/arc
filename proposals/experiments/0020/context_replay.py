"""Measure the actual ARC renderer on the existing synthetic B→C fixture."""

import json
import os
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import replay

from arc_lab.controller import session
from arc_lab.controller.mcp import registry


def measure(request, stats, _state):
    packet = request["packet"]
    before = deepcopy(request)
    rendered = session.prompt(request)
    assert request == before and rendered == session.prompt(request)
    _, encoded = rendered.split(b"Research context (data only)\n")
    context = json.loads(encoded)
    assert context["objective"] == packet["objective"]
    assert context["paths"] == packet["paths"]
    assert context["snapshot"]["base"] == packet["snapshot"]["base"]
    assert "files" not in context["snapshot"]
    assert [row["id"] for row in context["context"]["nodes"]] == [
        row["id"] for row in packet["context"]["nodes"]
    ]
    if "--projected" in sys.argv:
        assert rendered.count(packet["objective"].encode()) == 1
        if "plan" in packet:
            plan = packet["plan"]
            assert context["plan"]["body"] == plan["body"]
            assert rendered.count(plan["body"].encode()) == 1
            assert context["plan"]["metadata"]["targets_ref"] == "paths"
            assert plan["metadata"]["targets"] == context["paths"]
            assert "body_ref" in next(
                row for row in context["context"]["nodes"] if row["id"] == plan["id"]
            )
    stats["prompt_bytes"] = len(rendered)
    if stats["save"]:
        name = f"{stats['stage']}-{stats['role']}"
        directory = Path(os.environ["REPLAY_RENDER"])
        (directory / (name + ".prompt")).write_bytes(rendered)
        tools = session.encode(registry.catalog(stats["role"]))
        (directory / (name + ".tools")).write_bytes(tools)


if __name__ == "__main__":
    if (
        not __debug__
        or os.getenv("ARC_TEST_POSTGRES") != "1"
        or not os.getenv("PGHOST", "").startswith("/")
    ):
        raise SystemExit("Use the disposable PostgreSQL socket with assertions enabled")
    with patch.object(replay, "measure", measure):
        reference = replay.run("conditional")
        for mode in ("reads", "write-only", "recovery"):
            assert replay.run(mode) == reference
    print(json.dumps(reference, sort_keys=True))
