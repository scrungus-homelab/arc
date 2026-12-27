"""Replay a committed assignment with and without an extra goal decision."""

import io
import json
import os
from contextlib import redirect_stdout
from unittest.mock import patch

import replay

from arc_lab.controller import agenda
from arc_lab.controller.mcp import api


def run(disposition):
    events = []
    call, settle = api.call, agenda.review

    def inspect(req, stats, state):
        if req["role"] != "mastermind":
            return
        packet = req["packet"]
        planning = packet["context"]["planning"]
        assert planning["includes_planner"] and planning["assignments_complete"]
        assert not planning["assignments"]
        assert planning["capacity"] == state["capacity"]
        events.append(
            {
                "stage": stats["stage"],
                "revision": packet["agenda"]["revision"],
                "overlap_history": planning["overlap_history"],
            }
        )

    def record(db, token, request):
        if request["name"] != "investigations.create":
            return call(db, token, request)
        event = events[-1]
        args = request["arguments"]

        def invoke(name, **kw):
            result = call(db, token, {"name": name, "arguments": kw})
            assert "error" not in result, result
            return result

        matches = invoke(
            "investigations.check_overlap", title=args["title"], targets=args["targets"]
        )["matches"]
        result = call(db, token, request)
        assert result["status"] == "committed" and matches == result["overlaps"]
        assert bool(matches) == event["overlap_history"]
        event["matches"] = len(matches)
        listing = invoke("investigations.list")["items"]
        (queued,) = (i for i in listing if i["id"] == result["id"])
        assert queued["status"] == "queued"
        event["owner_assigned"] = bool(queued["owner"])
        assert not event["owner_assigned"]
        if disposition:
            staged = invoke(
                "goals.review",
                request_id="post-assignment",
                revision=event["revision"],
                reason="Candidate queued",
                outcome="retain",
                disposition=disposition,
            )
            event["response"] = staged["status"]
        return result

    def review(*args, **kwargs):
        try:
            key = settle(*args, **kwargs)
        except ValueError as exc:
            events[-1]["settlement"] = str(exc)
            raise
        events[-1]["settlement"] = "accepted"
        return key

    with (
        patch.object(replay, "measure", inspect),
        patch.object(api, "call", record),
        patch.object(agenda, "review", review),
        redirect_stdout(io.StringIO()),
    ):
        counts, submitted = replay.run("conditional")
    assert [(e["stage"], e["matches"]) for e in events] == [("B", 0), ("C", 2)]
    assert counts["acceptance"] == counts["implementation"] == 2
    assert counts["diagnostic"] == (2 if disposition == "await_result" else 0)
    assert counts["goal_review"] == (2 if disposition == "continue" else 0)
    if disposition:
        for e in events:
            assert e["response"] == "pending successful receipt"
            assert e["settlement"] == (
                "accepted"
                if disposition == "continue"
                else "missing outstanding result"
            )
    print(json.dumps({"disposition": disposition, "events": events, "counts": counts}))
    return submitted


if __name__ == "__main__":
    if (
        not __debug__
        or os.getenv("ARC_TEST_POSTGRES") != "1"
        or not os.getenv("PGHOST", "").startswith("/")
    ):
        raise SystemExit("Use disposable PostgreSQL on a local socket with assertions")
    baseline = run(None)
    for disposition in ("await_result", "continue"):
        assert run(disposition) == baseline
