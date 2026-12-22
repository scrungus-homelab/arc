"""Drive one durable workspace transition per tick. Never replay a Job POST."""

import json
import os
import time
import uuid

from . import handoff, mounted
from . import workspace as ws
from .live_jobs import template


def enabled():
    return os.getenv("ARC_WORKSPACE_TRANSPORT") == "mounted-v1"


def reserve(db, work, request, image):
    spec = work["spec"]
    snap = spec["snapshot"]
    role = request["role"]
    op = str(work["operation"])
    parent = None
    attachments = {}
    if role != "mastermind":
        previous = "mastermind" if role == "worker" else "worker"
        row, _, _, result = handoff.recover(db, op, previous)
        ws.require(row["state"] == "collected")
        parent = str(row["attempt"])
        if role == "worker":
            attachments = mounted.decode_artifacts(json.loads(result))
    identity = dict(
        operation=op,
        role=role,
        campaign=work["campaign"],
        parent=parent,
        workspace=str(uuid.uuid4()),
        attempt=str(uuid.uuid4()),
        main=snap["main"],
        base=snap["base"],
        package=spec["live"]["package"],
        image=image,
        expires=int(time.time()) + spec["live"].get("workspace_seconds", 172800),
        limit=spec["live"].get("workspace_bytes", mounted.MAX_INPUT),
    )
    key = handoff.allocate(db, identity, mounted.pack(request, attachments))
    return dict(
        workspace=identity["workspace"],
        manifest=key,
        resources=spec["live"].get("resources"),
    )


def poll(leader, runtime, request, body, resources=None):
    db = leader.db
    op, role = request["operation"], request["role"]
    row, raw, files, result = handoff.recover(db, op, role)
    meta = ws.open_manifest(raw, row["manifest"])
    ws.require(enabled() and mounted.unpack(files) == request)
    ws.require(body == template(meta["image"], request, dict(row, resources=resources)))
    key = row["manifest"]
    if row["state"] == "collected":
        record = json.loads(result)
        record.pop("attachments", None)
        return "completed", str(row["job_uid"]), record
    io = runtime.workspace

    def move(state, claims, job=None, output=None):
        with db.transaction():
            leader.fence()
            handoff.advance(db, op, role, key, state, *claims, job, output)

    if row["state"] == "allocated":
        move("preparing", io.claims(row, create=True))
        return
    claims = io.claims(row, create=False)
    ws.require(claims == (str(row["claim_uid"]), str(row["output_uid"])))
    if row["state"] == "preparing":
        if io.prepare(row, raw, files):
            move("sealed", claims)
        return
    uid = str(row["job_uid"]) if row["job_uid"] else None
    if row["state"] == "sealed":
        with db.transaction():
            leader.fence()
            owner = db.execute(
                """SELECT c.desired FROM arc_work w JOIN arc_campaign c
                             ON w.campaign=c.name WHERE w.operation=%s FOR UPDATE""",
                (op,),
            ).fetchone()
            intent = db.execute(
                """SELECT 1 FROM arc_workspace_event
                                 WHERE workspace=%s AND state='dispatching'""",
                (row["workspace"],),
            ).fetchone()
            if not intent:
                ws.require(owner["desired"] == "running")
                handoff.record(db, row["workspace"], "dispatching")
        if not intent:
            uid = runtime.dispatch(body)
    else:
        ws.require(row["state"] == "consuming")
    state, observed, header = runtime.observe(body, uid)
    if body["metadata"].get("namespace") == "gpu-batch" and runtime.observation:
        phase, reason = runtime.observation
        with db.transaction():
            leader.fence()
            db.execute(
                """INSERT INTO arc_gpu_event(operation,phase,job_uid,reason)
                        VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (op, phase, observed or uid, reason),
            )
    if state == "unknown" or not observed or uid and uid != observed:
        return "unknown", uid, None
    if row["state"] == "sealed":
        move("consuming", claims, observed)
    if state == "submitted":
        return state, observed, None
    ws.require(state == "completed" and header is not None)
    output = io.collect(row)
    if output is None:
        return
    record = mounted.check_result(request, key, header, output)
    move("collected", claims, observed, output)
    io.acknowledge(row)
    record.pop("attachments", None)
    return state, observed, record
