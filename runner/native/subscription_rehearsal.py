"""One explicitly authorized synthetic handoff on the dedicated subscription profile."""

import base64
import json
import os
import sys
import tempfile
import time
import uuid
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from mounted_rehearsal import certificates, kubectl, local_api

from arc_lab.controller import (
    control,
    dispatch,
    handoff,
    live_jobs,
    mounted,
    storage,
    transfer,
)
from arc_lab.controller import workspace as ws

NS = "arc-inference"


def get(kind, name):
    data = kubectl("-n", NS, "get", kind, name, "--ignore-not-found", "-ojson")
    return json.loads(data) if data else None


def cleanup(kind, name, uid):
    obj = get(kind, name)
    if obj and obj["metadata"]["uid"] == uid:
        kubectl("-n", NS, "delete", kind, name, "--timeout=80s")


def run(stack, root, report, image, helper, lookup=None, worker_only=False):
    from psycopg.types.json import Jsonb

    ws.require(os.getenv("ARC_TEST_POSTGRES") == "1")
    ws.require(get("pvc", "subscription-profile")["status"]["phase"] == "Bound")
    ws.require(
        not any(
            j.get("status", {}).get("active")
            for j in json.loads(kubectl("-n", NS, "get", "jobs", "-ojson"))["items"]
        )
    )
    op = lookup["operation"] if lookup else str(uuid.uuid4())

    def log(**values):
        print(json.dumps(values), flush=True)
        report.write(json.dumps(values) + "\n")
        report.flush()
        os.fsync(report.fileno())

    log(operation=op)
    certificates(root)
    folder = root / "arc-transfer"
    name = "arc-transfer-tls"
    # Create exclusively. The short-lived certificate authenticates transfer only.
    kubectl(
        "-n",
        NS,
        "create",
        "secret",
        "generic",
        name,
        *["--from-file=" + str(folder / f) for f in ("ca.crt", "tls.crt", "tls.key")],
    )
    secret_uid = kubectl(
        "-n", NS, "get", "secret", name, "-ojsonpath={.metadata.uid}"
    ).decode()
    stack.callback(cleanup, "secret", name, secret_uid)
    stack.enter_context(patch.object(transfer, "CERTS", root / "arc-scheduler"))
    local_api(stack, root, [NS])
    os.environ.update(
        ARC_WORKSPACE_TRANSPORT="mounted-v1",
        ARC_WORKSPACE_STORAGE="local-path",
        ARC_TRANSFER_IMAGE=helper,
    )
    db = stack.enter_context(storage.connect())
    schema = "probe_" + uuid.UUID(op).hex
    db.execute("CREATE SCHEMA " + schema)
    db.execute("SET search_path TO " + schema)
    storage.migrate(db)
    leader = control.Coordinator(db, "synthetic", None)
    rt = live_jobs.Runtime(None, NS)
    marker = uuid.uuid4().hex
    snapshot = dict(
        base="1" * 40,
        main="2" * 40,
        files={"sample.txt": marker + "\n", "padding.txt": "x" * 105000},
    )
    spec = dict(snapshot=snapshot, live=dict(package="3" * 40))
    db.execute(
        """INSERT INTO arc_campaign(name,repository,package,mode,desired,activity,config,budget,spent,approved)
       VALUES ('probe','fixture/test',%s,'fixture','running','reserved','{}',0,0,1)""",
        ("3" * 40,),
    )
    db.execute(
        "INSERT INTO arc_work(operation,campaign,generation,spec,state) VALUES (%s,'probe',1,%s,'reserved')",
        (op, Jsonb(spec)),
    )
    work = db.execute("SELECT * FROM arc_work WHERE operation=%s", (op,)).fetchone()
    if worker_only:
        # A deterministic producer fixture, never a subscription receipt.
        parent = dispatch.reserve(
            db,
            work,
            dict(role="mastermind", operation=op, packet=dict(snapshot=snapshot)),
            image,
        )
        fake = [str(uuid.uuid4()) for _ in range(3)]
        for state in ("preparing", "sealed"):
            handoff.advance(db, op, "mastermind", parent["manifest"], state, *fake[:2])
        handoff.advance(db, op, "mastermind", parent["manifest"], "consuming", *fake)
        fixture = ws.encode(
            dict(
                synthetic=True,
                attachments={
                    "instructions.bin": base64.b64encode(
                        (marker + "\n").encode()
                    ).decode()
                },
            )
        )
        handoff.advance(
            db, op, "mastermind", parent["manifest"], "collected", *fake, fixture
        )
        log(synthetic_producer=True)
    for role in ("worker",) if worker_only else ("mastermind", "worker"):
        task = (
            "Run this single shell command exactly from /work: `cp ./sample.txt /handoff/instructions.bin`. Do not use Git or run any other commands."
            if role == "mastermind"
            else "Run this single shell command exactly from /work: `cp /input/tree/artifacts/instructions.bin ./result.txt`. Do not use Git or run any other commands."
        )
        req = dict(
            role=role,
            operation=op,
            model="subscription-default",
            effort="medium",
            timeout=180,
            packet=dict(
                snapshot=snapshot,
                instruction=task + " Do not print contents. Reply done in one word.",
            ),
        )
        if lookup:
            ws.require(role == lookup["role"])
            req["journal"] = {k: lookup[k] for k in ("manifest", "receipt")}
        row = dispatch.reserve(db, work, req, image)
        wid = row["workspace"]
        body = live_jobs.template(image, req, row)
        log(role=role, workspace=wid, manifest=row["manifest"])
        try:
            for _ in range(290):
                try:
                    outcome = dispatch.poll(leader, rt, req, body)
                except (ConnectionError, TimeoutError):
                    outcome = None
                if outcome and outcome[0] != "submitted":
                    break
                time.sleep(1)
            else:
                raise TimeoutError(role)
            state, uid, result = outcome
            log(role=role, job_uid=uid, state=state)
            if lookup:
                saved = result["recovered"]
                files = mounted.decode_artifacts(saved)
                log(
                    verified=saved["receipt"] == lookup["receipt"],
                    state=saved["state"],
                    exits=[entry.get("exit_code") for entry in saved["log"]],
                    count=len(files),
                    expected_size=len(files.get("instructions.bin", b"")),
                    changes=len(saved["value"]["changes"]),
                )
                return
            ws.require(
                state == "completed" and result and result["state"] == "finished"
            )
            log(
                role=role,
                receipt=result["receipt"],
                input_tokens=result["input_tokens"],
                output_tokens=result["output_tokens"],
                tools=len(result.get("log", [])),
            )
            log(
                exits=[i.get("exit_code") for i in result.get("log", [])],
                changed_count=len(result["value"].get("changes", {})),
            )
            _, _, _, data = handoff.recover(db, op, role)
            record = json.loads(data)
            if role == "mastermind":
                ws.require(
                    mounted.decode_artifacts(record)
                    == {"instructions.bin": (marker + "\n").encode()}
                )
            else:
                ws.require(record["value"]["changes"] == {"result.txt": marker + "\n"})
            ws.require(any(e.get("exit_code") == 0 for e in result.get("log", [])))
            ws.require(not kubectl("-n", NS, "logs", "job/" + body["metadata"]["name"]))
            ws.require(
                marker.encode()
                not in kubectl("-n", NS, "get", "job,pod,event", "-ojson")
            )
        finally:
            for job in (
                body["metadata"]["name"],
                "arc-prepare-" + wid,
                "arc-collect-" + wid,
            ):
                obj = get("job", job)
                if obj:
                    ws.require(obj["metadata"]["name"] == job)
                    cleanup("job", job, obj["metadata"]["uid"])
            for claim in ("w-" + wid, "o-" + wid):
                obj = get("pvc", claim)
                if obj and obj["metadata"]["labels"].get("arc.io/workspace") == wid:
                    cleanup("pvc", claim, obj["metadata"]["uid"])
    log(verified=True)


if __name__ == "__main__":
    flag, image, helper, destination = sys.argv[1:]
    ws.require(
        flag in ("--approved-two-turns", "--offline-lookup", "--approved-worker")
    )
    lookup = None
    if flag == "--offline-lookup":
        lookup = {}
        for line in Path(os.environ["ARC_TEST_RECEIPT"]).read_text().splitlines():
            item = json.loads(line)
            if "operation" in item or "role" in item:
                lookup.update(item)
        ws.require(all(lookup.get(k) for k in ("operation", "manifest", "receipt")))
    with ExitStack() as stack:
        output = stack.enter_context(open(destination, "x"))
        run(
            stack,
            Path(stack.enter_context(tempfile.TemporaryDirectory())),
            output,
            image,
            helper,
            lookup,
            flag == "--approved-worker" or bool(lookup and lookup["role"] == "worker"),
        )
