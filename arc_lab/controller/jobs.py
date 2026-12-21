"""Credential-free synthetic CPU Jobs used to rehearse controller upgrades."""

import json
import os
import ssl
import urllib.error
import urllib.request
from pathlib import Path

from .storage import digest, encode

SERVICE = Path("/var/run/secrets/kubernetes.io/serviceaccount")
PROGRAM = """import sys,time
time.sleep(15)
n = int(sys.argv[1])
keys = list(range(n))
index = set(keys)
assert all(k in index for k in keys)
assert sum(keys.index(k)+1 for k in keys)==n*(n+1)//2
"""


class Kubernetes:
    def __init__(self):
        self.namespace = os.environ["ARC_JOB_NAMESPACE"]
        self.image = os.environ["ARC_WORKER_IMAGE"]
        self.identity = dict(
            image=self.image, program=digest(PROGRAM.encode()), namespace=self.namespace
        )
        self.tls = ssl.create_default_context(cafile=str(SERVICE / "ca.crt"))

        from .live import Live
        self.fixtures = os.getenv("ARC_FIXTURES")=="1"
        self.live = Live(self.tls) if os.getenv("ARC_SUBSCRIPTION_IMAGE") else None
        self.agent = AgentJobs(self.tls) if os.getenv("ARC_SANDBOX_IMAGE") else None

    def request(self, path="", body=None, pods=False):
        url = f"https://kubernetes.default.svc/apis/batch/v1/namespaces/{self.namespace}/jobs{path}"
        if pods:
            url = f"https://kubernetes.default.svc/api/v1/namespaces/{self.namespace}/pods{path}"
        req = urllib.request.Request(
            url,
            data=encode(body) if body else None,
            headers={
                "Authorization": "Bearer " + (SERVICE / "token").read_text().strip(),
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, context=self.tls, timeout=5) as res:
                return json.load(res)
        except urllib.error.HTTPError as error:
            if (error.code == 409 and body) or (error.code == 404 and not body):
                return None
            raise

    def submit(self, spec):
        if spec["executor"] != self.identity:
            return
        key = digest(encode(spec))
        meta = {"name": "arc-" + spec["operation"], "annotations": {"arc.io/spec": key}}
        container = dict(
            name="lookup",
            image=self.image,
            command=["python3", "-I", "-B", "-c", PROGRAM, "512"],
            resources={
                "requests": {"cpu": "25m", "memory": "32Mi"},
                "limits": {"cpu": "250m", "memory": "64Mi"},
            },
            securityContext=dict(
                allowPrivilegeEscalation=False,
                readOnlyRootFilesystem=True,
                capabilities={"drop": ["ALL"]},
            ),
        )
        pod = dict(
            restartPolicy="Never",
            automountServiceAccountToken=False,
            containers=[container],
            securityContext=dict(
                runAsNonRoot=True,
                runAsUser=65532,
                seccompProfile={"type": "RuntimeDefault"},
            ),
        )
        job = dict(
            backoffLimit=0,
            activeDeadlineSeconds=120,
            ttlSecondsAfterFinished=86400,
            template={"metadata": {"labels": {"app": "arc-fixture"}}, "spec": pod},
        )
        created = self.request(
            body=dict(apiVersion="batch/v1", kind="Job", metadata=meta, spec=job)
        )

        return created["metadata"]["uid"] if created else None

    def observe(self, spec):
        if spec["executor"]["namespace"] != self.namespace:
            return "unknown", {}
        job = self.request("/arc-" + spec["operation"])
        if not job or job["metadata"]["annotations"].get("arc.io/spec") != digest(
            encode(spec)
        ):
            return "unknown", {}
        # Verify the workload itself. An annotation alone is insufficient evidence.
        pod = job["spec"]["template"]["spec"]
        containers = pod.get("containers", [])
        if len(containers) != 1 or pod.get("initContainers") or pod.get("automountServiceAccountToken") is not False:
            return "unknown", {}
        container = containers[0]
        command = container.get("command", [])
        if (container.get("image") != spec["executor"]["image"]
                or len(command) != 6 or command[:4] != ["python3","-I","-B","-c"]
                or digest(command[4].encode()) != spec["executor"]["program"]
                or command[5] != "512" or container.get("args")):
            return "unknown", {}
        conditions = {
            c["type"]
            for c in job.get("status", {}).get("conditions", [])
            if c["status"] == "True"
        }
        uid = job["metadata"]["uid"]
        if "Failed" in conditions:
            return "failed", {"job_uid": uid}
        if "Complete" not in conditions:
            return "submitted", {"job_uid": uid}
        return "finished", dict(
            operation=spec["operation"],
            spec=digest(encode(spec)),
            job_uid=job["metadata"]["uid"],
            verdict="synthetic lookup passed",
        )

class AgentJobs(Kubernetes):
    def __init__(self, tls):
        self.tls = tls
        self.namespace = "arc-staging-agents"
        self.identity = dict(namespace=self.namespace, image=os.environ["ARC_SANDBOX_IMAGE"])

    def pods(self, uid):
        from uuid import UUID
        path = "?labelSelector=batch.kubernetes.io%2Fcontroller-uid%3D" + str(UUID(uid))
        return self.request(path, pods=True)["items"]
