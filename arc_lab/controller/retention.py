"""Report workspace storage and retire only verified, idle claim copies."""

import os
import time

from . import handoff
from . import workspace as ws


def report(db):
    return db.execute("""SELECT campaign,category,retention,count(*) AS objects,
        sum(bytes) AS bytes FROM arc_workspace_inventory
        GROUP BY campaign,category,retention ORDER BY campaign,category""").fetchall()


def candidates(db):
    return db.execute("""SELECT s.workspace,s.operation,s.role,s.state,s.claim_uid,s.output_uid,
        s.job_uid,s.manifest,w.campaign,w.state AS work_state,
        (s.role='grade' AND w.spec->'live'->'resources'->>'gpu_count'='1') AS gpu
        FROM arc_workspace s JOIN arc_work w USING(operation)
        WHERE s.state <> 'removed' ORDER BY s.workspace""").fetchall()


def disposition(db, row, io):
    if row["state"] not in ("collected", "cleaning") or row["work_state"] not in (
        "finished",
        "failed",
    ):
        return "unresolved"
    recovered = handoff.recover(
        db, row["operation"], row["role"], key=row["manifest"], archive=True
    )
    current, raw, _, result = recovered
    ws.require(
        result
        and all(
            current[k] == row[k]
            for k in (
                "workspace",
                "manifest",
                "claim_uid",
                "output_uid",
                "job_uid",
                "state",
            )
        )
    )
    meta = ws.open_manifest(raw, row["manifest"], at=0)
    if not row.get('disposable') and time.time() < meta["expires"]:
        return "retained"
    if io.busy(row):
        return "in-use"
    return "expired"


def retire(db, row, io):
    # The intent commits before the first delete. On restart, missing claims are
    # expected only for that intent. Never follow a name to a replacement UID.
    def move(state):
        handoff.advance(
            db,
            row["operation"],
            row["role"],
            row["manifest"],
            state,
            str(row["claim_uid"]),
            str(row["output_uid"]),
            str(row["job_uid"]),
        )

    if disposition(db, row, io) != "expired":
        return
    if row["state"] == "collected":
        ws.require(
            io.claims(row, create=False)
            == (str(row["claim_uid"]), str(row["output_uid"]))
        )
        move("cleaning")
    if io.busy(row):
        return
    if row.get("gpu"):
        io.release_helpers(row)
    removed = True
    for prefix, field in (("w-", "claim_uid"), ("o-", "output_uid")):
        path = "/" + prefix + str(row["workspace"])
        claim = io.api(path)
        if not claim:
            continue
        removed = False
        ws.require(claim["metadata"]["uid"] == str(row[field]))
        if not claim["metadata"].get("deletionTimestamp"):
            io.api(
                path,
                "DELETE",
                dict(
                    kind="DeleteOptions",
                    apiVersion="v1",
                    preconditions=dict(
                        uid=str(row[field]),
                        resourceVersion=claim["metadata"]["resourceVersion"],
                    ),
                ),
            )
    if removed:
        move("removed")


def inventory(db, live, apply=False):
    rows = candidates(db)
    known = set()
    for row in rows:
        io = (live.evaluator if row["role"] == "grade" else live.agent).workspace
        if row.get("gpu"):
            io = live.gpu.workspace
        key = str(row["workspace"])
        known.add((io.runtime.namespace, key))
        status = disposition(db, row, io)
        yield dict(
            workspace=key, campaign=row["campaign"], state=row["state"], status=status
        )
        if apply and status == "expired":
            retire(db, row, io)
    for rt in [live.agent, live.evaluator] + (
        [live.gpu] if os.getenv("ARC_GRM_ENABLED") == "1" else []
    ):
        for claim in rt.workspace.api("?labelSelector=arc.io%2Fworkspace")["items"]:
            wid = claim["metadata"]["labels"]["arc.io/workspace"]
            if (rt.namespace, wid) not in known:
                yield dict(
                    workspace=wid, namespace=rt.namespace, status="orphan-review"
                )


def sweep_one(db, live):
    """After receipts are archived, reclaim one idle scratch pair per tick."""
    # Keep headroom for new turns. The archived manifest, inputs and receipt
    # remain in the database after verified, idle PVC copies are reclaimed.
    row = db.execute("""WITH idle AS (
        SELECT s.workspace,s.operation,s.role,s.state,s.claim_uid,s.output_uid,
               s.job_uid,s.manifest,w.campaign,w.state AS work_state,w.updated,
               (s.role='grade' AND w.spec->'live'->'resources'->>'gpu_count'='1') AS gpu,
               count(*) OVER (PARTITION BY s.role='grade') > 12 AS disposable,
               coalesce((w.spec#>>'{live,workspace_seconds}')::integer,172800) AS lifetime
        FROM arc_workspace s JOIN arc_work w USING(operation)
        WHERE s.state IN ('collected','cleaning') AND s.result IS NOT NULL
        AND w.state IN ('finished','failed'))
        SELECT * FROM idle WHERE disposable OR state='cleaning'
        OR updated < now()-make_interval(secs=>lifetime)
        ORDER BY updated,workspace LIMIT 1""").fetchone()
    if row:
        runtime = live.gpu if row["gpu"] else live.evaluator if row["role"] == "grade" else live.agent
        retire(db, row, runtime.workspace)
