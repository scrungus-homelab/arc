"""Turn-local yields become durable only with a verified, metered receipt."""

import json
from psycopg.types.json import Jsonb

from . import agent_env, environments, secret_filter
from .repository import validate_changes
from .repository_tools import EXCLUDE, SENSITIVE
from .storage import digest, encode, store


def stage(db, turn, args):
    c, spec = turn["campaign"], turn["spec"]
    build = environments.status(db, c, args["build"])
    if (
        not spec.get("plan")
        or spec.get("integration")
        or spec.get("nomination")
        or turn["role"] != "worker"
        or build["failure"]
        or set(build["requirements"])
        <= set(spec.get("environment", {}).get("inventory", []))
    ):
        raise ValueError("not a blocked investigation")
    row = db.execute(
        """SELECT environment_requirements FROM arc_frontier
          WHERE campaign=%s AND id=%s AND operation=%s AND status='active'
          AND cancellation IS NULL""",
        (c, spec["plan"]["id"], turn["operation"]),
    ).fetchone()
    if not row:
        raise ValueError("investigation no longer active")
    requirements = sorted(set(row["environment_requirements"] + build["requirements"]))
    environments.resolve(db, [], requirements)
    return dict(status="pending successful receipt"), dict(
        args, kind="yield_for_environment", requirements=requirements
    )


def scope(spec):
    snap, plan = spec["snapshot"], spec["plan"]
    return digest(
        encode(
            dict(
                approval=spec["revision"],
                base=snap["base"],
                main=snap.get("main"),
                files=spec.get("workspace", snap["files"]),
                plan=plan["id"],
                metadata=plan["metadata"],
                paths=spec["live"]["paths"],
                assigned=spec.get("task_paths"),
                purpose=spec.get("methodology"),
                package=spec.get("package"),
            )
        )
    )


def checked(db, campaign, spec, checkpoint):
    changes = checkpoint["changes"]
    if checkpoint["campaign"] != campaign or checkpoint["scope"] != scope(spec):
        raise ValueError("Source or scope changed. Replan the investigation.")
    if (
        len(encode(checkpoint)) > 256 * 1024
        or "task_paths" in spec
        and set(changes) - set(spec["task_paths"])
        or changes
        and (
            spec.get("methodology")
            or spec["plan"]["metadata"].get("expected_output") == "report"
        )
        or any(
            EXCLUDE.search(k) or SENSITIVE.search(v or "") for k, v in changes.items()
        )
        or any(SENSITIVE.search(checkpoint[key]) for key in ("completed", "resume"))
        or secret_filter.contains(checkpoint, agent_env.resolve(db, campaign))
    ):
        raise ValueError(
            "Cannot resume protected, oversized or out-of-scope edits. Replan the investigation."
        )
    return validate_changes(
        spec.get("workspace", spec["snapshot"]["files"]), changes, spec["live"]["paths"]
    )


def save(db, w, report, result, pending):
    spec, c = w["spec"], w["campaign"]
    checkpoint = dict(
        pending,
        campaign=c,
        operation=str(w["operation"]),
        scope=scope(spec),
        changes=result["value"].get("changes", {}),
    )
    # A second yield must preserve the first turn's edits, relative to the
    # original workspace. Store only the cumulative patch, never the process.
    if spec.get("continuation"):
        original = spec["continuation"]["checkpoint"]
        prior = load(db, original)
        initial = dict(spec)
        initial.pop("workspace", None)
        if "inherited" in spec:
            initial["workspace"] = spec["inherited"]
        if prior["scope"] != scope(initial):
            raise ValueError("stale checkpoint")
        files = checked(db, c, spec, checkpoint)
        from .live import delta

        checkpoint.update(
            scope=scope(initial),
            changes=delta(
                initial.get("workspace", initial["snapshot"]["files"]), files
            ),
        )
        spec = initial
    checked(db, c, spec, checkpoint)
    key = store(db, encode(checkpoint))
    if not db.execute(
        """UPDATE arc_frontier SET status='queued',operation=NULL,
        environment_requirements=%s,environment_checkpoint=%s,environment_build=%s,
        revision=revision+1 WHERE campaign=%s AND operation=%s AND id=%s
        AND status='active' AND cancellation IS NULL RETURNING id""",
        (
            Jsonb(pending["requirements"]),
            key,
            pending["build"],
            c,
            w["operation"],
            spec["plan"]["id"],
        ),
    ).fetchone():
        raise ValueError("inactive investigation")
    db.execute(
        "UPDATE arc_node SET metadata=metadata||%s WHERE campaign=%s AND id=%s",
        (Jsonb(dict(yielded=True)), c, report),
    )
    return key


def load(db, key):
    row = db.execute("SELECT data FROM arc_artifact WHERE digest=%s", (key,)).fetchone()
    if not row or digest(bytes(row["data"])) != key:
        raise ValueError("Cannot verify checkpoint. Replan the investigation.")
    return json.loads(bytes(row["data"]))


def restore(db, w):
    spec = w["spec"]
    row = db.execute(
        """SELECT environment_checkpoint FROM arc_frontier
        WHERE campaign=%s AND operation=%s AND status='active'""",
        (w["campaign"], w["operation"]),
    ).fetchone()
    if not row or not row["environment_checkpoint"]:
        return
    key = row["environment_checkpoint"]
    saved = load(db, key)
    if not set(saved["requirements"]) <= set(spec["environment"]["inventory"]):
        raise ValueError("Missing required tools for continuation")
    files = checked(db, w["campaign"], spec, saved)
    if "workspace" in spec:
        spec["inherited"] = spec["workspace"]
    spec["workspace"] = files
    spec["continuation"] = dict(
        checkpoint=key,
        **{k: saved[k] for k in ("operation", "completed", "resume", "build")}
    )
