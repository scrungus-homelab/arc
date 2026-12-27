"""Human-only evaluator installation. No model tool can call this path."""

import base64
import json
import os
import re
import uuid
from pathlib import Path

from psycopg.types.json import Jsonb

from . import chat, control, execution, live, peer_relay
from .repository import _path, _scope
from .storage import audit, digest, encode


def require(
    condition, message="Invalid evaluator draft. Revise it before installation."
):
    if not condition:
        raise ValueError(message)


def parse(answer):
    if "```arc-evaluator" not in answer:
        rules = chat.proposed_checks(answer)
        if rules:
            return {"checks": rules}
        return None
    blocks = re.findall(
        r"^```arc-evaluator\n(.*?)\n```[ \t]*$", answer, re.DOTALL | re.MULTILINE
    )
    scripts = re.findall(
        r"^```python\n(.*?)\n```[ \t]*$", answer, re.DOTALL | re.MULTILINE
    )
    require(len(blocks) == len(scripts) == 1 and answer.count("```") == 4)
    from .products import unique

    spec = json.loads(blocks[0], object_pairs_hook=unique)
    require(type(spec) is dict and set(spec) == {"method", "paths", "cases"})
    require(type(spec["method"]) is str and 1 <= len(spec["method"].strip()) <= 1000)
    require(type(spec["paths"]) is list and 1 <= len(spec["paths"]) <= 32)
    paths = {_path(path) for path in spec["paths"]}
    require(len(paths) == len(spec["paths"]))
    cases = spec["cases"]
    require(type(cases) is list and 3 <= len(cases) <= 12)
    seen = set()
    for case in cases:
        require(type(case) is dict and set(case) == {"baseline", "candidate", "expect"})
        require(case["expect"] in ("passed", "failed", "measured"))
        for files in (case["baseline"], case["candidate"]):
            require(
                type(files) is dict
                and files.keys() <= paths
                and all(type(v) is str for v in files.values())
            )
        seen.add(case["expect"])
    require(len(seen) == 3, "Include passing, failing and inconclusive examples.")
    spec["source"] = scripts[0]
    require(
        scripts[0].strip()
        and len(encode(spec)) <= 32768
        and "\x00" not in scripts[0]
        and "\\u0000" not in encode(spec).decode()
    )
    return {"program": spec}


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
                m["answer"],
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
        AND kind='evaluator' AND state='answered' FOR UPDATE""",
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
        and not m["answer"].lstrip().startswith("Question:")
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
    value = parse(m["answer"])
    require(value)
    exact, prefixes = _scope(row["config"].get("paths", ["**"]))
    paths = (
        value["program"]["paths"]
        if "program" in value
        else [c["path"] for c in value["checks"]]
    )
    require(
        all(path in exact or path.startswith(prefixes) for path in paths),
        "Evaluator inputs are outside editable paths.",
    )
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
