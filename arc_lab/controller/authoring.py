"""Human-only evaluator installation. No model tool can call this path."""

import base64
import json
import os
import uuid
from pathlib import Path

from psycopg.types.json import Jsonb

from . import checks, chat, control, execution, live, peer_relay
from .repository import _path, _scope
from .storage import audit, digest, encode


class ProposalError(ValueError):
    """A fixed user-safe explanation that the proposing agent can act on."""


def require(
    condition, message="Invalid evaluator draft. Revise it before installation."
):
    if not condition:
        raise ProposalError(message)


def validate(value):
    """The only input to review is an explicit, structured implementation."""
    require(type(value) is dict)
    if set(value) == {"checks"}:
        try:
            checks.validate(value["checks"])
        except ValueError as exc:
            raise ProposalError(str(exc)) from exc
        return value
    require(set(value) == {"program"}, "Submit one program or one list of checks.")
    spec = value["program"]
    require(type(spec) is dict and set(spec) == {"method", "paths", "cases", "source"})
    require(type(spec["method"]) is str and 1 <= len(spec["method"].strip()) <= 1000)
    require(type(spec["paths"]) is list and 1 <= len(spec["paths"]) <= 32)
    paths = set()
    for index, path in enumerate(spec["paths"], 1):
        try:
            paths.add(_path(path))
        except ValueError as exc:
            raise ProposalError(
                f"Input path {index} must be repository-relative, at most 200 characters. "
                "Use letters, digits, internal spaces, underscores, hyphens and dots. "
                "No hidden, empty or traversal components."
            ) from exc
    require(len(paths) == len(spec["paths"]), "Remove duplicate evaluator paths.")
    cases = spec["cases"]
    require(type(cases) is list and 3 <= len(cases) <= 12)
    seen = set()
    for index, case in enumerate(cases, 1):
        require(type(case) is dict and set(case) == {"baseline", "candidate", "expect"})
        require(
            case["expect"] in ("passed", "failed", "measured"),
            f"Case {index} must expect passed, failed or measured.",
        )
        for files in (case["baseline"], case["candidate"]):
            require(
                type(files) is dict
                and files.keys() <= paths
                and all(type(v) is str for v in files.values()),
                f"Case {index} must use declared paths and text file contents.",
            )
        seen.add(case["expect"])
    require(len(seen) == 3, "Include passing, failing and inconclusive examples.")
    source = spec["source"]
    require(
        type(source) is str
        and source.strip()
        and "\x00" not in source
        and "\\u0000" not in encode(spec).decode()
    )
    size = len(encode(spec))
    require(
        size <= 32768,
        f"Program and examples use {size} encoded bytes. Reduce to 32768 bytes.",
    )
    return {"program": spec}


def check_paths(config, value):
    exact, prefixes = _scope(config.get("paths", ["**"]))
    paths = (
        value["program"]["paths"]
        if "program" in value
        else [c["path"] for c in value["checks"]]
    )
    require(
        all(path in exact or path.startswith(prefixes) for path in paths),
        "Evaluator inputs are outside editable paths.",
    )


def propose(db, token, active, row, name, args):
    """Stage an immutable review item on this live turn. No execution or approval."""
    from .mcp.api import chat_grant
    from . import suggestions

    value = {k: v for k, v in args.items() if k != "request_id"}
    require("\\u0000" not in encode(value).decode())
    column = "proposal"
    if name == "evaluator.propose":
        validate(value)
        if row:
            require(
                row["github_project"]
                and not execution.grant_for(row)
                and not row["config"].get("program")
                and not row["config"].get("checks"),
                "This campaign already has a grading contract.",
            )
            check_paths(row["config"], value)
        else:
            require(
                "checks" in value,
                "Create the campaign before proposing a Python evaluator.",
            )
    elif name == "mission.propose":
        require(value["mission"].strip())
    else:
        require(name == "research.propose" and value["kind"] in suggestions.ACTIONS)
        revisit = value.pop("revisit", False)
        suggestions.validate(value)
        if not revisit:
            require(
                not db.execute(
                    """SELECT 1 FROM arc_message old JOIN arc_message current
                ON old.thread=current.thread WHERE current.request=%s AND old.review='rejected'
                AND old.suggestion->>'identity'=%s""",
                    (active["request"], suggestions.fingerprint(value)),
                ).fetchone(),
                "Already dismissed.",
            )
        value = dict(
            payload=value,
            version=1,
            impact=suggestions.impact(db, row, value),
            identity=suggestions.fingerprint(value),
        )
        column = "suggestion"
    with db.transaction():
        m = db.execute(
            "SELECT objective,proposal,suggestion FROM arc_message WHERE request=%s FOR UPDATE",
            (active["request"],),
        ).fetchone()
        require(m and chat_grant(db, token) == active, "Turn inactive.")
        if row:
            require(
                m["objective"] == row["config"].get("objective"), "The mission changed."
            )
        if m["proposal"] or m["suggestion"]:
            require(m[column] == value, "Already submitted a proposal on this turn.")
        else:
            db.execute(
                f"UPDATE arc_message SET {column}=%s WHERE request=%s",
                (Jsonb(value), active["request"]),
            )
    return {"status": "submitted for owner review after this reply"}


def fingerprint(row, m):
    return digest(
        encode(
            [
                row["name"],
                row["repository"],
                row["package"],
                row["revision"],
                str(m["request"]),
                m["objective"],
                m["proposal"],
                os.getenv("ARC_CHECKS_IMAGE"),
            ]
        )
    )


def receipt(db, action, identifier):
    result = db.execute(
        """SELECT changes->>'digest' AS digest FROM arc_audit
           WHERE request=%s AND action=%s""",
        (action + ":" + str(identifier), action + "_evaluator"),
    ).fetchone()
    return result["digest"] if result else None


def review(db, data):
    thread, row = chat.scope(db, data, None)
    require(
        row
        and row["desired"] == "paused"
        and row["run_intent"] == "paused"
        and not control.active(db, row["name"]),
        "Pause and drain research before installing an evaluator.",
    )
    require(
        row["github_project"] and not execution.grant_for(row),
        "This campaign has a protected grading contract.",
    )
    m = db.execute(
        """SELECT * FROM arc_message WHERE request=%s AND thread=%s
        AND (proposal->'program' IS NOT NULL OR proposal->'checks' IS NOT NULL) AND state='answered' FOR UPDATE""",
        (uuid.UUID(data["request"]), thread["id"]),
    ).fetchone()
    require(
        m and m["objective"] and m["objective"] == row["config"].get("objective"),
        "The mission changed. Revise the evaluator first.",
    )
    m["installed"] = receipt(db, "install", m["request"])
    if (
        m["installed"]
        and data["verb"] == "install_evaluator"
        and m["installed"] == data.get("digest")
    ):
        return None
    require(
        m["review"] != "rejected"
        and not m["installed"]
        and not db.execute(
            """SELECT 1 FROM arc_message WHERE thread=%s AND parent=%s AND state!='failed'""",
            (thread["id"], m["request"]),
        ).fetchone(),
        "This draft was closed or revised.",
    )
    require(
        not row["config"].get("checks") and not row["config"].get("program"),
        "An evaluator is already configured. Existing protections were kept.",
    )
    key = fingerprint(row, m)
    require(
        data.get("digest") == key,
        "Campaign or draft changed. Reopen chat and validate again.",
    )
    value = validate(m["proposal"])
    check_paths(row["config"], value)
    return row, m, key, value


def command(db, data):
    with db.transaction():
        reviewed = review(db, data)
        if reviewed is None:
            return
        row, m, key, value = reviewed
        if data["verb"] == "install_evaluator":
            require(
                receipt(db, "validate", key) == key,
                "Validate this exact draft before installing it.",
            )
            row["config"].update(value)
            live.policy(row)
            db.execute(
                """UPDATE arc_campaign SET config=%s,approved=NULL,approval_binding=NULL,
                revision=revision+1,updated=now() WHERE name=%s""",
                (Jsonb(row["config"]), row["name"]),
            )
            db.execute(
                "UPDATE arc_message SET review='accepted' WHERE request=%s",
                (m["request"],),
            )
            audit(
                db,
                "install:" + str(m["request"]),
                row["name"],
                "install_evaluator",
                "dashboard",
                "Owner accepted validated draft",
                {"digest": key, "revision": row["revision"] + 1},
            )
            return
    # Never hold campaign or conversation locks across container execution.
    if program := value.get("program"):
        packet = {
            "purpose": "product",
            "campaign": row["name"],
            "image": os.environ["ARC_SUBSCRIPTION_IMAGE"],
            "producer": Path(__file__).with_name("evaluator_runner.py").read_text(),
            "input": encode(program).decode(),
        }

        def allowed():
            return bool(
                db.execute(
                    """SELECT 1 FROM arc_campaign WHERE name=%s AND revision=%s AND desired='paused'""",
                    (row["name"], row["revision"]),
                ).fetchone()
            )

        reply = peer_relay.exchange(packet, allowed)
        require(
            "prepared" in reply,
            "Offline validation unavailable or timed out. Check the evaluator and retry.",
        )
        actual = json.loads(base64.b64decode(reply["prepared"], validate=True))
        expected = [case["expect"] for case in program["cases"]]
        require(type(actual) is list and len(actual) == len(expected))
        for i, (got, want) in enumerate(zip(actual, expected), 1):
            require(
                got == want,
                f"Case {i} did not return {want}. Revise the evaluator or its example.",
            )
    with db.transaction():
        review(db, data)
        if not receipt(db, "validate", key):
            audit(
                db,
                "validate:" + key,
                row["name"],
                "validate_evaluator",
                "dashboard",
                "Owner validated evaluator draft",
                {"digest": key, "message": str(m["request"])},
            )
