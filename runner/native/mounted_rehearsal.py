"""Run the production reconciler with three credential-free synthetic Job images."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

from workspace_probe import environment, kubectl

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from test_live_controller import Research

from arc_lab.controller import dispatch, live, live_jobs, transfer, volumes
from arc_lab.controller import workspace as ws


def certificates(root):
    def openssl(*argv):
        subprocess.run(
            ["openssl", *argv], cwd=root, check=True, stderr=subprocess.DEVNULL
        )

    openssl(
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-days",
        "1",
        "-addext",
        "keyUsage=critical,keyCertSign,cRLSign",
        "-subj",
        "/CN=probe",
        "-keyout",
        "ca.key",
        "-out",
        "ca.crt",
    )
    for name in ("arc-transfer", "arc-scheduler"):
        d = root / name
        d.mkdir()
        (d / "ca.crt").write_bytes((root / "ca.crt").read_bytes())
        (d / "names").write_text("subjectAltName=DNS:" + name + "\n")
        openssl(
            "req",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-subj",
            "/CN=" + name,
            "-keyout",
            str(d / "tls.key"),
            "-out",
            str(d / "request"),
        )
        openssl(
            "x509",
            "-req",
            "-days",
            "1",
            "-in",
            str(d / "request"),
            "-CA",
            "ca.crt",
            "-CAkey",
            "ca.key",
            "-CAcreateserial",
            "-extfile",
            str(d / "names"),
            "-out",
            str(d / "tls.crt"),
        )


def offline_template(*args, **kwargs):
    body = live_jobs.template(*args, **kwargs)
    p = body["spec"]["template"]["spec"]
    c = p["containers"][0]
    if c["name"] == "agent":
        for k in ("appArmorProfile", "seccompProfile", "procMount"):
            c["securityContext"].pop(k)
        for items in (p["volumes"], c["volumeMounts"]):
            items[:] = [v for v in items if v["name"] != "profile"]
    return body


def local_api(stack, root, namespaces):
    server = subprocess.Popen(
        ["kubectl", "proxy", "--address=127.0.0.1", "--port=0"],
        stdout=subprocess.PIPE,
        text=True,
    )
    stack.callback(server.wait)
    stack.callback(server.terminate)
    addr = server.stdout.readline().strip().split()[-1]
    ws.require(addr.startswith("127.0.0.1:"))
    original = urllib.request.urlopen

    def proxy(request, **kw):
        url = request.full_url
        ws.require(any("/namespaces/" + ns + "/" in url for ns in namespaces))
        try:
            return original(
                urllib.request.Request(
                    url.replace("https://kubernetes.default.svc", "http://" + addr),
                    data=request.data,
                    method=request.get_method(),
                    headers={"Content-Type": "application/json"},
                ),
                timeout=10,
            )
        except urllib.error.HTTPError as e:
            if e.code not in (404, 409):
                print(e.code, json.loads(e.read()).get("message", "")[:450], flush=True)
            raise

    (root / "token").write_text("unused")
    from arc_lab.controller import jobs

    for module in (jobs, volumes):
        stack.enter_context(patch.object(module, "SERVICE", root))
    stack.enter_context(patch.object(urllib.request, "urlopen", proxy))


def exercise(stack, root, agent, grade):
    certificates(root)
    controller = Research()
    controller.mounted_jobs = True
    controller.setUp()
    stack.callback(controller.doCleanups)
    namespaces = [stack.enter_context(environment()) for _ in range(2)]
    for ns in namespaces:
        folder = root / "arc-transfer"
        kubectl(
            "-n",
            ns,
            "create",
            "secret",
            "generic",
            "arc-transfer-tls",
            *[
                "--from-file=" + str(folder / f)
                for f in ("ca.crt", "tls.crt", "tls.key")
            ],
        )
    stack.enter_context(patch.object(transfer, "CERTS", root / "arc-scheduler"))
    for module in (live, dispatch):
        stack.enter_context(patch.object(module, "template", offline_template))
    local_api(stack, root, namespaces)
    controller.jobs.live.agent = live_jobs.Runtime(None, namespaces[0])
    controller.jobs.live.evaluator = live_jobs.Runtime(None, namespaces[1])
    alternate = root / "alternate"
    shutil.copytree(controller.repo_path, alternate)
    repos = {"demo": controller.repo_path, "second": alternate}

    @contextmanager
    def local_repository(name, project):
        from arc_lab.controller.repository import Repository

        ws.require(project == "owner/" + name)
        with tempfile.TemporaryDirectory() as path:
            yield Repository(
                path, str(repos[name]), dict(PATH=os.environ["PATH"], HOME=path)
            )

    controller.jobs.live.repository = local_repository
    marker = os.urandom(16).hex()
    controller.p.update(
        transport="mounted-v1", evaluator=grade, guidance=marker + "a" * 100000
    )
    os.environ.update(
        ARC_WORKSPACE_TRANSPORT="mounted-v1",
        ARC_WORKSPACE_STORAGE="local-path",
        TEST_GRANTS=json.dumps(
            {
                "demo": controller.p,
                "second": dict(
                    controller.p, repository="owner/second", guidance=marker
                ),
            }
        ),
        ARC_SUBSCRIPTION_IMAGE=agent,
    )
    controller.change("pause", revision=2)
    controller.change("approve", revision=3)
    controller.change(
        "create", name="second", mode="subscription", package="a" * 40, model="demo"
    )
    from arc_lab.controller import graph, storage

    # This storage rehearsal uses a deterministic launcher without model tools.
    # Supply the investigation before dispatch, independently of the turn receipt.
    with controller.db.transaction():
        for name in repos:
            graph.add(
                controller.db,
                name,
                dict(kind="investigation", title="index", body="try indexing"),
                "operator",
            )

    previous = os.getenv("ARC_REHEARSAL_PREVIOUS")
    current = Path(__file__).resolve().parents[2]
    trees = [Path(previous).resolve() if previous else current, current]
    releases = [
        (tree / "REVISION").read_text().strip() if previous else label
        for tree, label in zip(trees, ("A", "B"))
    ]
    ws.require(releases[0] != releases[1])
    controller.db.close()
    controller.db = controller.connection()
    child = None

    def stop():
        if child:
            child.stdin.close()
            ws.require(child.wait(timeout=30) == 0)
            child.stdout.close()

    stack.callback(stop)

    def start(index, interrupt=False):
        nonlocal child
        stop()
        child = subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("rehearse_process.py"))],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        config = dict(
            tree=str(trees[index]),
            root=str(root),
            schema=controller.schema,
            repos={k: str(v) for k, v in repos.items()},
            namespaces=namespaces,
            release=releases[index],
            interrupt=interrupt,
        )
        child.stdin.write(json.dumps(config) + "\n")
        print("Coordinator", releases[index], flush=True)

    start(0, True)
    phase = 0
    last = None
    for _ in range(360):
        child.stdin.write("tick\n")
        child.stdin.flush()
        response = child.stdout.readline().strip()
        ws.require(response in ("ok", "interrupted"))
        works = controller.db.execute(
            "SELECT campaign,state,spec->>'framework' AS release FROM arc_work ORDER BY campaign"
        ).fetchall()
        rows = controller.db.execute(
            "SELECT campaign,s.role,s.state,s.job_uid FROM arc_workspace s JOIN arc_work USING(operation) ORDER BY campaign,s.role"
        ).fetchall()
        if rows != last:
            print([(r["campaign"], r["role"], r["state"]) for r in rows], flush=True)
            last = rows
        if any(w["state"] in ("failed", "unknown") for w in works):
            raise RuntimeError("synthetic campaign blocked")
        if response == "interrupted":
            ws.require(phase == 0 and len(works) == 1)
            ws.require(
                controller.db.execute("SELECT count(*) AS n FROM arc_usage").fetchone()[
                    "n"
                ]
                == 1
            )
            ws.require(
                any(r["state"] == "collected" and r["role"] == "worker" for r in rows)
            )
            start(1)
            controller.change("approve", name="second", revision=1)
            phase = 1
        elif phase == 1 and any(
            r["state"] == "consuming"
            and r["campaign"] == "second"
            and r["role"] == "worker"
            for r in rows
        ):
            start(0)
            phase = 2
        if len(works) == 2 and all(w["state"] == "finished" for w in works):
            break
        time.sleep(1)
    ws.require(
        phase == 2
        and works
        == [
            dict(campaign="demo", state="finished", release=releases[0]),
            dict(campaign="second", state="finished", release=releases[1]),
        ]
    )
    ws.require(len(rows) == 6 and len({r["job_uid"] for r in rows}) == 6)
    for repo in repos.values():

        def git(*args):
            return (
                subprocess.check_output(["git", "-C", str(repo), *args])
                .decode()
                .strip()
            )

        ws.require(git("show", "arc/research:lookup.txt") == "indexed")
        ws.require(git("rev-list", "--count", "main..arc/research") == "1")
        ws.require(git("rev-parse", "main") == controller.tip)
    ws.require(
        [c["spent"] for c in controller.control.campaigns(controller.db)] == [6, 6]
    )
    ws.require(
        controller.db.execute("SELECT count(*) n FROM arc_usage").fetchone()["n"] == 4
    )
    for ns in namespaces:
        objects = kubectl("-n", ns, "get", "job,pod,event,pvc", "-ojson")
        ws.require(marker.encode() not in objects)
        for pod in kubectl("-n", ns, "get", "pod", "-oname").decode().split():
            ws.require(not kubectl("-n", ns, "logs", pod))
    from arc_lab.controller import handoff, retention

    runtime = controller.jobs.live
    db = controller.db
    preview = list(retention.inventory(db, runtime))
    ws.require(
        len(preview) == 6 and all(item["status"] == "retained" for item in preview)
    )
    backup = os.getenv("ARC_TEST_DATABASE_CONTAINER")
    if backup:
        ws.require(backup.startswith("arc-test-"))
        command = ["podman", "exec", "-i", backup]
        snapshot = subprocess.check_output(
            command
            + ["pg_dump", "-U", "postgres", "-Fc", "-n", controller.schema, "postgres"]
        )
        subprocess.run(command + ["createdb", "-U", "postgres", "restored"], check=True)
        subprocess.run(
            command + ["pg_restore", "-U", "postgres", "-e", "-d", "restored"],
            input=snapshot,
            check=True,
        )
        with (
            patch.dict(os.environ, PGDATABASE="restored"),
            storage.connect() as restored,
        ):
            restored.execute("SET search_path TO " + controller.schema)
            ws.require(retention.report(db) == retention.report(restored))
            for row in retention.candidates(db):
                args = (row["operation"], row["role"])
                ws.require(
                    handoff.recover(restored, *args) == handoff.recover(db, *args)
                )
        print("Archive restored with matching bytes", flush=True)
    # Simulate the normal Job TTL elapsing. The PVC protection controller can
    # retain a claim until all terminal pods referencing it have been removed.
    for ns in namespaces:
        jobs = json.loads(kubectl("-n", ns, "get", "jobs", "-ojson"))["items"]
        for job in jobs:
            name = job["metadata"]["name"]
            ws.require(
                name.startswith(
                    (
                        "arc-prepare-",
                        "arc-collect-",
                        "arc-mastermind-",
                        "arc-worker-",
                        "arc-grade-",
                    )
                )
            )
            kubectl(
                "-n",
                ns,
                "wait",
                "--for=condition=Complete",
                "job/" + name,
                "--timeout=45s",
            )
            kubectl(
                "-n",
                ns,
                "patch",
                "job",
                name,
                "--type=merge",
                "-p",
                '{"spec":{"ttlSecondsAfterFinished":1}}',
            )
        kubectl("-n", ns, "wait", "--for=delete", "pod", "--all", "--timeout=60s")
    with patch("time.time", return_value=2**40):
        for _ in range(35):
            list(retention.inventory(db, runtime, apply=True))
            if not retention.candidates(db):
                break
            time.sleep(1)
    ws.require(
        not retention.candidates(db) and not list(retention.inventory(db, runtime))
    )
    print("Mounted transport and claim retirement passed", flush=True)


if __name__ == "__main__":
    ws.require(os.getenv("ARC_TEST_POSTGRES") == "1")
    agent, grade, helper = sys.argv[1:]
    os.environ["ARC_TRANSFER_IMAGE"] = helper
    with ExitStack() as stack:
        exercise(
            stack,
            Path(stack.enter_context(tempfile.TemporaryDirectory())),
            agent,
            grade,
        )
