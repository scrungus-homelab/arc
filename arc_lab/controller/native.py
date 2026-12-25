"""Native sandbox staging. Reserve and recover each agent Job independently."""

import json
import re

from psycopg.types.json import Jsonb

from .storage import digest, encode


def template(spec, role):
    if role not in ("mastermind", "worker"):
        raise ValueError("invalid role")
    executor = spec["agent"]
    image = executor["image"]
    if not re.fullmatch(r"registry\.lab/arc/sandbox@sha256:[a-f0-9]{64}", image):
        raise ValueError("unapproved sandbox image")
    key = digest(encode(spec))
    name = "arc-" + role + "-" + spec["operation"]
    mounts = [dict(name=n, mountPath="/" + n) for n in ("profile", "work", "tmp")]
    container = dict(
        name="agent", image=image, args=[role, key], volumeMounts=mounts,
        resources=dict(requests={"cpu": "50m", "memory": "96Mi"},
                       limits={"cpu": "1", "memory": "512Mi"}),
        securityContext=dict(allowPrivilegeEscalation=False, readOnlyRootFilesystem=True,
                             capabilities=dict(drop=["ALL"]), procMount="Unmasked",
                             appArmorProfile=dict(type="Unconfined"),
                             seccompProfile=dict(type="Unconfined")),
    )
    pod = dict(
        automountServiceAccountToken=False, enableServiceLinks=False, hostUsers=False,
        restartPolicy="Never", terminationGracePeriodSeconds=2,
        securityContext=dict(runAsNonRoot=True, runAsUser=65532, runAsGroup=65532,
                             fsGroup=65532, seccompProfile=dict(type="RuntimeDefault")),
        containers=[container],
        volumes=[dict(name=m["name"], emptyDir=dict(sizeLimit="16Mi")) for m in mounts],
    )
    return dict(apiVersion="batch/v1", kind="Job",
                metadata=dict(name=name, annotations={"arc.io/spec": key}),
                spec=dict(backoffLimit=0, activeDeadlineSeconds=120, ttlSecondsAfterFinished=86400,
                          template=dict(metadata=dict(labels={"app": "arc-agent"}), spec=pod)))


def matches(actual, expected):
    """Kubernetes defaults add fields. All pinned fields must still match."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(matches(actual.get(k), v) for k, v in expected.items())
    if isinstance(expected, list):
        return (isinstance(actual, list) and len(actual) == len(expected)
                and all(matches(a, b) for a, b in zip(actual, expected)))
    return type(actual) is type(expected) and actual == expected


def observe(backend, body, uid):
    name = body["metadata"]["name"]
    job = backend.request("/" + name)
    if not matches(job, body):
        return "unknown", uid, None
    observed = job["metadata"].get("uid")
    if not observed or (uid and observed != uid):
        return "unknown", uid, None
    spec = job["spec"]["template"]["spec"]
    c = spec["containers"][0]
    if (spec.get("initContainers") or spec.get("hostPID") or spec.get("hostIPC")
            or spec.get("hostNetwork") or c.get("command") or c.get("env") or c.get("envFrom")
            or c.get("lifecycle") or c["securityContext"].get("privileged")):
        return "unknown", observed, None
    conditions = {x["type"] for x in job.get("status", {}).get("conditions", [])
                  if x.get("status") == "True"}
    if "Failed" in conditions:
        return "failed", observed, None
    if "Complete" not in conditions:
        return "submitted", observed, None
    pods = backend.pods(observed)
    if len(pods) != 1:
        return "unknown", observed, None
    pod = pods[0]
    owners = pod["metadata"].get("ownerReferences", [])
    statuses = pod.get("status", {}).get("containerStatuses", [])
    if (not any(o.get("controller") and o.get("uid") == observed for o in owners)
            or len(statuses) != 1 or statuses[0].get("name") != "agent"
            or statuses[0].get("restartCount") != 0):
        return "unknown", observed, None
    end = statuses[0].get("state", {}).get("terminated", {})
    try:
        result = json.loads(end.get("message", ""))
    except (ValueError, TypeError):
        return "unknown", observed, None
    role, key = c["args"]
    value = {"mastermind": "index", "worker": "set"}[role]
    if end.get("exitCode") != 0 or result != dict(role=role, key=key, value=value):
        return "unknown", observed, None
    return "finished", observed, dict(**result, job_uid=observed, pod_uid=pod["metadata"]["uid"])


def advance(leader, op):
    """Return True once both sealed receipts exist. Caller then runs the independent CPU Job."""
    db = leader.db
    with db.transaction():
        leader.fence()
        from .storage import lock_owner
        lock_owner(db, op)
        work = db.execute("""SELECT w.*,c.desired,c.mode FROM arc_work w JOIN arc_campaign c
            ON w.campaign=c.name WHERE w.operation=%s FOR UPDATE""", (op,)).fetchone()
        if work["mode"] != "fixture" or work["state"] != "reserved":
            return False
        rows = db.execute("SELECT * FROM arc_turn WHERE operation=%s", (op,)).fetchall()
        turns = {r["role"]: r for r in rows}
        role = next((r for r in ("mastermind", "worker")
                     if r not in turns or turns[r]["state"] != "finished"), None)
        if role is None:
            return True
        current = turns.get(role)
        if current and current["state"] not in ("dispatching", "submitted"):
            return False
        if not current and work["desired"] != "running":
            return True  # Standard coordinator cancels the unsubmitted evaluation.
        spec = work["spec"]
        agent = leader.backend.agent
        if not current:
            if agent.identity != spec["agent"]:
                return False
            inputs = dict(spec, parent=turns["mastermind"]["receipt"] if turns else None)
            body = template(inputs, role)
            if not db.execute("""INSERT INTO arc_turn(operation,role,slot,spec,state)
                    VALUES (%s,%s,'offline',%s,'dispatching') ON CONFLICT DO NOTHING
                    RETURNING role""", (op, role, Jsonb(body))).fetchone():
                return False
            db.execute("UPDATE arc_campaign SET activity=%s WHERE name=%s", (role, work["campaign"]))
            uid = None
        else:
            body = current["spec"]
            uid = current["job_uid"]
    if not current:
        created = agent.request(body=body)
        uid = created["metadata"]["uid"] if created else None
    state, uid, result = observe(agent, body, uid)
    with db.transaction():
        leader.fence()
        db.execute("""UPDATE arc_turn SET state=%s,job_uid=%s,receipt=%s,updated=now()
            WHERE operation=%s AND role=%s AND state IN ('dispatching','submitted')""",
            (state, uid, Jsonb(result) if result else None, op, role))
        if state in ("unknown", "failed"):
            db.execute("UPDATE arc_work SET state=%s,updated=now() WHERE operation=%s", (state, op))
            db.execute("""UPDATE arc_campaign SET activity='blocked',revision=revision+1,
                desired=CASE WHEN desired='stopped' THEN desired ELSE 'paused' END,
                blockers=blockers||%s,updated=now() WHERE name=%s""",
                (Jsonb([f"{op} {role} {state}, reconcile before retry"]), work["campaign"]))
    return False
