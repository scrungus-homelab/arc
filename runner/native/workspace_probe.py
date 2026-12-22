"""Operator-run disposable storage probe. No product, provider or production access."""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from arc_lab.controller import workspace as w

reader = """
import errno, os, sys
from pathlib import Path
from workspace import verify
import json, hashlib
data = verify('/input/tree',Path('/input/manifest').read_bytes(),sys.argv[1])
assert len(data['source/code']) > 90000
assert data['artifacts/blob'] == bytes(range(256))
assert not Path('/var/run/secrets/kubernetes.io/serviceaccount/token').exists()
try:
    Path('/input/test').touch()
except OSError as e:
    assert e.errno == errno.EROFS
else:
    raise RuntimeError('input writable')
assert os.getuid() == 65532
role=json.loads(data['request.json'])['role']
if role=='mastermind':
    result=data['artifacts/blob'][::-1]
elif role=='worker':
    assert data['artifacts/handoff']==bytes(range(256))[::-1]
    result=hashlib.sha256(data['source/code']+data['artifacts/handoff']).digest()
else:
    assert data['source/code'].endswith(data['artifacts/patch'])
    result=b'passed'
if Path('/output').exists():
    Path('/output/result').write_bytes(result)
Path('/dev/termination-log').write_text(sys.argv[1])
"""
writer = """
import base64,json,sys
from pathlib import Path
root=Path('/input')
packet=json.load(sys.stdin)
for name, data in packet.items():
    path=root/name
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:
        f.write(base64.b64decode(data,validate=True))
"""


def kubectl(*args, data=None):
    return subprocess.check_output(["kubectl", *args], input=data, timeout=110)


def create(ns, kind, name, **fields):
    body = dict(
        apiVersion="batch/v1" if kind == "Job" else "v1",
        kind=kind,
        metadata=dict(name=name),
        **fields,
    )
    if kind == "NetworkPolicy":
        body["apiVersion"] = "networking.k8s.io/v1"
    if ns:
        body["metadata"]["namespace"] = ns
    else:
        body["metadata"]["labels"] = {
            "pod-security.kubernetes.io/enforce": "restricted"
        }
    return json.loads(kubectl("create", "-f", "-", "-ojson", data=w.encode(body)))


def pod(image, claim, digest=None, userns=True, output=None):
    c = dict(
        name="probe",
        image=image,
        command=[
            "python3",
            "-B",
            "-c",
            reader if digest else "import time;time.sleep(240)",
        ],
        args=[digest] if digest else [],
        securityContext=dict(
            allowPrivilegeEscalation=False,
            readOnlyRootFilesystem=True,
            capabilities=dict(drop=["ALL"]),
        ),
        resources=dict(
            requests=dict(cpu="10m", memory="32Mi"),
            limits=dict(cpu="1", memory="128Mi"),
        ),
        env=[dict(name="PYTHONPATH", value="/libarc")],
        volumeMounts=[
            dict(name="input", mountPath="/input", readOnly=bool(digest)),
            dict(name="lib", mountPath="/libarc", readOnly=True),
        ],
    )
    spec = dict(
        restartPolicy="Never",
        hostUsers=not userns,
        automountServiceAccountToken=False,
        enableServiceLinks=False,
        terminationGracePeriodSeconds=1,
        securityContext=dict(
            runAsNonRoot=True,
            runAsUser=65532,
            runAsGroup=65532,
            fsGroup=65532,
            seccompProfile=dict(type="RuntimeDefault"),
        ),
        volumes=[
            dict(
                name="input",
                persistentVolumeClaim=dict(claimName=claim, readOnly=bool(digest)),
            ),
            dict(name="lib", configMap=dict(name="probe")),
        ],
        containers=[c],
    )

    if output:
        spec["volumes"].append(
            dict(name="output", persistentVolumeClaim=dict(claimName=output))
        )
        c["volumeMounts"].append(dict(name="output", mountPath="/output"))
    return spec


def claim(ns, name, storage):
    return create(
        ns,
        "PersistentVolumeClaim",
        name,
        spec=dict(
            storageClassName=storage,
            accessModes=["ReadWriteOnce"],
            resources=dict(requests=dict(storage="64Mi")),
        ),
    )["metadata"]["uid"]


def transfer(ns, image, volume, packet=None):
    spec = pod(image, volume)
    if packet is None:
        spec["volumes"][0]["persistentVolumeClaim"]["readOnly"] = True
        spec["containers"][0]["volumeMounts"][0]["readOnly"] = True
    create(ns, "Pod", "transfer", spec=spec)
    kubectl("-n", ns, "wait", "--for=condition=Ready", "pod/transfer", "--timeout=75s")
    command = ["-n", ns, "exec", "-i", "transfer", "--", "python3", "-B", "-c"]
    if packet is None:
        result = kubectl(
            *command,
            "from workspace import collect; import sys; sys.stdout.buffer.write(collect('/input',{'result':256})['result'])",
            data=b"",
        )
    else:
        result = kubectl(
            *command,
            writer,
            data=w.encode({k: base64.b64encode(v).decode() for k, v in packet.items()}),
        )
    w.require(not kubectl("-n", ns, "logs", "transfer"))
    kubectl("-n", ns, "delete", "pod", "transfer", "--timeout=45s")
    return result


def step(ns, image, storage, op, role):
    from arc_lab.controller import handoff as h
    from arc_lab.controller import storage as pg

    db = pg.connect()
    schema = "probe_" + uuid.UUID(op).hex
    if role == "mastermind":
        db.execute("CREATE SCHEMA " + schema)
    db.execute("SET search_path TO " + schema)
    pg.migrate(db)
    parent = None
    if role == "mastermind":
        db.execute(
            """INSERT INTO arc_campaign(name,repository,package,mode,activity,config,budget,spent)
                      VALUES ('probe','fixture/test',%s,'fixture','paused','{}',0,0)""",
            ("3" * 40,),
        )
        db.execute(
            "INSERT INTO arc_work(operation,campaign,generation,spec,state) VALUES (%s,'probe',1,'{}','reserved')",
            (op,),
        )
        source = uuid.uuid4().hex.encode() + b"x" * 100000
    else:
        previous = "mastermind" if role == "worker" else "worker"
        prior, _, inputs, result = h.recover(db, op, previous)
        w.require(prior["state"] == "collected")
        parent = str(prior["attempt"])
        source = inputs["source/code"]
    attempt = str(uuid.uuid4())
    workspace = str(uuid.uuid4())
    files = {
        "source/code": source,
        "artifacts/blob": bytes(range(256)),
        "request.json": w.encode({"role": role}),
    }
    if role == "worker":
        files["artifacts/handoff"] = result
    if role == "grade":
        w.require(result == bytes.fromhex(w.digest(source + bytes(range(256))[::-1])))
        files["source/code"] = source + result
        files["artifacts/patch"] = result
    meta = dict(
        operation=op,
        campaign="probe",
        attempt=attempt,
        workspace=workspace,
        parent=parent,
        base="1" * 40,
        main="2" * 40,
        package="3" * 40,
        image=image,
        limit=200000,
        expires=int(time.time()) + 900,
        role=role,
    )
    digest = h.allocate(db, meta, files)
    raw = w.seal(meta, files)
    volume = "w-" + workspace
    output = "o-" + workspace
    uid = claim(ns, volume, storage)
    out_uid = claim(ns, output, storage)
    h.advance(db, op, role, digest, "preparing", uid, out_uid)
    packet = {"tree/" + k: v for k, v in files.items()}
    packet["manifest"] = raw
    transfer(ns, image, volume, packet)
    h.advance(db, op, role, digest, "sealed", uid, out_uid)
    marker = source[:32]
    for i in range(2 if role == "worker" else 1):
        name = "read-" + (attempt if i == 0 else str(uuid.uuid4()))
        current = json.loads(kubectl("-n", ns, "get", "pvc", volume, "-ojson"))
        w.require(current["metadata"]["uid"] == uid)
        w.require(
            json.loads(kubectl("-n", ns, "get", "pvc", output, "-ojson"))["metadata"][
                "uid"
            ]
            == out_uid
        )
        job = create(
            ns,
            "Job",
            name,
            spec=dict(
                backoffLimit=0,
                activeDeadlineSeconds=90,
                template=dict(
                    spec=pod(
                        image, volume, digest, role != "grade", None if i else output
                    )
                ),
            ),
        )
        if i == 0:
            job_uid = job["metadata"]["uid"]
            h.advance(db, op, role, digest, "consuming", uid, out_uid, job_uid)
        kubectl(
            "-n", ns, "wait", "--for=condition=Complete", "job/" + name, "--timeout=95s"
        )
        observed = json.loads(
            kubectl("-n", ns, "get", "pods", "-l", "job-name=" + name, "-ojson")
        )
        (item,) = observed["items"]
        w.require(
            item["metadata"]["ownerReferences"][0]["uid"] == job["metadata"]["uid"]
        )
        w.require(
            item["status"]["containerStatuses"][0]["state"]["terminated"]["message"]
            == digest
        )
        w.require(not kubectl("-n", ns, "logs", "job/" + name))
        print(role, i, job["metadata"]["uid"], digest, flush=True)
    w.require(
        json.loads(kubectl("-n", ns, "get", "pvc", output, "-ojson"))["metadata"]["uid"]
        == out_uid
    )
    data = transfer(ns, image, output)
    h.advance(db, op, role, digest, "collected", uid, out_uid, job_uid, data)
    objects = kubectl("-n", ns, "get", "job,pod,event,cm,pvc", "-ojson")
    w.require(marker not in objects and base64.b64encode(marker)[:40] not in objects)
    if role == "grade":
        w.require(data == b"passed")
        w.require(
            db.execute(
                "SELECT count(*) n FROM arc_workspace WHERE state='collected'"
            ).fetchone()["n"]
            == 3
        )
    db.close()


@contextmanager
def environment():
    namespace = "arc-probe-" + uuid.uuid4().hex[:12]
    print(namespace, flush=True)
    created = create(None, "Namespace", namespace)
    try:
        create(
            namespace,
            "NetworkPolicy",
            "deny",
            spec=dict(podSelector={}, policyTypes=["Ingress", "Egress"]),
        )
        create(
            namespace,
            "ConfigMap",
            "probe",
            immutable=True,
            data={"workspace.py": Path(w.__file__).read_text()},
        )
        yield namespace
    finally:
        existing = json.loads(kubectl("get", "ns", namespace, "-ojson"))
        if existing["metadata"]["uid"] == created["metadata"]["uid"]:
            kubectl("delete", "ns", namespace, "--timeout=100s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--storage", required=True)
    parser.add_argument("--step", nargs=3, help=argparse.SUPPRESS)
    args = parser.parse_args()
    w.require(os.environ.get("ARC_TEST_POSTGRES") == "1")
    if args.step:
        ns, op, role = args.step
        w.require(re.fullmatch("arc-probe-[0-9a-f]{12}", ns))
        step(ns, args.image, args.storage, op, role)
        sys.exit(0)
    w.require(re.fullmatch(r"[a-z0-9./:_-]+@sha256:[a-f0-9]{64}", args.image))
    with ExitStack() as stack:
        agents = stack.enter_context(environment())
        grader = stack.enter_context(environment())
        op = str(uuid.uuid4())
        for role in ("mastermind", "worker", "grade"):
            subprocess.run(
                [
                    sys.executable,
                    __file__,
                    *sys.argv[1:],
                    "--step",
                    grader if role == "grade" else agents,
                    op,
                    role,
                ],
                check=True,
            )
