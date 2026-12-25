"""Pinned Kubernetes Jobs for subscription turns and credential-free evaluation."""

import base64
import json
import re
import urllib.request

from . import resources, session
from .jobs import SERVICE, AgentJobs
from .native import matches
from .storage import digest, encode


def template(image, request, workspace=None):
    role = request["role"]
    agent = role in ("mastermind", "worker")
    if role not in ("mastermind", "worker", "grade"):
        raise ValueError("bad role")
    prefix = "subscription" if agent else "evaluator"
    if not re.fullmatch(
        r"registry\.lab/arc/" + prefix + r"@sha256:[a-f0-9]{64}", image
    ):
        raise ValueError("unapproved image")
    raw = encode(request)
    argument = b"" if workspace else session.request_bytes(raw)
    if agent and (
        type(request["timeout"]) is not int
        or not 1 <= request["timeout"] <= session.MAX_TIMEOUT
    ):
        raise ValueError("invalid subscription timeout")
    if len(argument) > 90000:
        raise ValueError("oversized packet")
    volumes = ["tmp", "work"]
    security = dict(
        allowPrivilegeEscalation=False,
        readOnlyRootFilesystem=True,
        capabilities=dict(drop=["ALL"]),
    )
    if agent:
        security.update(
            procMount="Unmasked",
            appArmorProfile=dict(type="Unconfined"),
            seccompProfile=dict(type="Unconfined"),
        )
        volumes.append("profile")
    c = dict(
        name="agent" if agent else "evaluator",
        image=image,
        args=[base64.b64encode(argument).decode()],
        securityContext=security,
        volumeMounts=[dict(name=n, mountPath="/" + n) for n in volumes],
        resources=dict(
            requests=dict(cpu="50m", memory="96Mi"),
            limits=dict(cpu="1" if agent else "4", memory="1Gi" if agent else "8Gi"),
        ),
    )
    pod = dict(
        automountServiceAccountToken=False,
        enableServiceLinks=False,
        restartPolicy="Never",
        terminationGracePeriodSeconds=2,
        securityContext=dict(
            runAsNonRoot=True,
            runAsUser=65532,
            runAsGroup=65532,
            fsGroup=65532,
            seccompProfile=dict(type="RuntimeDefault"),
        ),
        containers=[c],
        volumes=[
            dict(name=n, emptyDir=dict(sizeLimit=("256Mi" if workspace and n == "tmp" else "16Mi") if agent else "8Gi"))
            for n in ("tmp", "work")
        ],
    )
    if agent:
        pod["hostUsers"] = False
        pod["volumes"].append(
            dict(
                name="profile",
                persistentVolumeClaim=dict(claimName="subscription-profile"),
            )
        )
    binding = digest(raw)
    if workspace:
        binding = workspace["manifest"]
        c["args"] = ["mounted-v1", binding]
        for name, claim_prefix, ro in (("input", "w-", True), ("output", "o-", False)):
            pod["volumes"].append(
                dict(
                    name=name,
                    persistentVolumeClaim=dict(
                        claimName=claim_prefix + str(workspace["workspace"]),
                        **({"readOnly": True} if ro else {}),
                    ),
                )
            )
            c["volumeMounts"].append(
                dict(
                    name=name,
                    mountPath="/" + name,
                    **({"readOnly": True} if ro else {}),
                )
            )
        if role == "mastermind":
            pod["volumes"].append(dict(name="handoff", emptyDir=dict(sizeLimit="4Mi")))
            c["volumeMounts"].append(dict(name="handoff", mountPath="/handoff"))
        elif role == "worker":
            pod["volumes"].append(
                dict(name="artifacts-out", emptyDir=dict(sizeLimit="4Mi"))
            )
            c["volumeMounts"].append(
                dict(name="artifacts-out", mountPath="/artifacts-out")
            )
    job = dict(
        apiVersion="batch/v1",
        kind="Job",
        metadata=dict(
            name="arc-" + role + "-" + request["operation"],
            annotations={"arc.io/spec": binding},
        ),
        spec=dict(
            backoffLimit=0,
            activeDeadlineSeconds=max(420, request["timeout"] + 70) if agent else 7200,
            ttlSecondsAfterFinished=86400,
            template=dict(metadata=dict(labels={"app": "arc-" + prefix}), spec=pod),
        ),
    )
    if workspace and role == "grade" and ("seed_batch" in request or "grade_retry" in request):
        job["metadata"]["name"] = "arc-grade-" + str(workspace["workspace"])
    if workspace and role == "grade" and workspace.get("resources"):
        return resources.configure(job, workspace["resources"])
    return job


class Runtime(AgentJobs):
    def __init__(self, tls, namespace):
        from .volumes import Volumes

        self.tls, self.namespace = tls, namespace
        self.workspace = Volumes(self)

    def dispatch(self, body):
        created = self.request(body=body)
        return created["metadata"]["uid"] if created else None

    def payload(self, pod):
        name = pod["metadata"]["name"]
        if not re.fullmatch(r"[a-z0-9.-]+", name):
            raise ValueError("invalid pod name")
        request = urllib.request.Request(
            f"https://kubernetes.default.svc/api/v1/namespaces/{self.namespace}/pods/{name}/log"
            f"?container=agent&limitBytes={session.MAX_FRAME}",
            headers={
                "Authorization": "Bearer " + (SERVICE / "token").read_text().strip()
            },
        )
        with urllib.request.urlopen(request, context=self.tls, timeout=10) as response:
            frame = response.read(session.MAX_FRAME + 1)
        if len(frame) > session.MAX_FRAME:
            raise ValueError("oversized pod output")
        return frame

    def observe(self, body, uid):
        job = self.request("/" + body["metadata"]["name"])
        self.observation = None
        if self.namespace == "gpu-batch":
            reason = next(
                (
                    c.get("reason")
                    for c in (job or {}).get("status", {}).get("conditions", [])
                    if c.get("type") == "Failed" and c.get("status") == "True"
                ),
                None,
            )
            self.observation = (resources.phase(job), reason)
        if not matches(job, resources.expected(body, job)):
            if self.namespace == "gpu-batch" and job:
                self.observation = ("unverified", "TemplateMismatch")
            return "unknown", uid, None
        observed = job["metadata"]["uid"]
        if uid and observed != uid:
            if self.namespace == "gpu-batch":
                self.observation = ("unverified", "IdentityMismatch")
            return "unknown", uid, None
        conditions = {
            item["type"]
            for item in job.get("status", {}).get("conditions", [])
            if item.get("status") == "True"
        }
        if "Failed" in conditions:
            # A terminal, identified offline check can be rerun in a new workspace.
            if (body["spec"]["template"]["spec"]["containers"][0]["name"] == "evaluator"
                    and "Complete" not in conditions and not job["status"].get("active")
                    and observed and self.namespace != "gpu-batch"):
                return "grade_failed", observed, None
            return "unknown", observed, None
        if "Complete" not in conditions:
            return "submitted", observed, None
        pods = self.pods(observed)
        if len(pods) != 1:
            return "unknown", observed, None
        pod = pods[0]
        owners = pod["metadata"].get("ownerReferences", [])
        statuses = pod.get("status", {}).get("containerStatuses", [])
        if (
            not any(o.get("controller") and o.get("uid") == observed for o in owners)
            or len(statuses) != 1
            or statuses[0].get("restartCount") != 0
            or not matches(pod["spec"], body["spec"]["template"]["spec"])
        ):
            return "unknown", observed, None
        spec = pod["spec"]
        container = spec["containers"][0]
        if container["name"] == "agent" and (
            any(
                spec.get(k)
                for k in (
                    "initContainers",
                    "ephemeralContainers",
                    "hostPID",
                    "hostIPC",
                    "hostNetwork",
                )
            )
            or any(
                container.get(k)
                for k in ("command", "env", "envFrom", "lifecycle", "workingDir")
            )
            or container["securityContext"].get("privileged")
            or container.get("terminationMessagePath", "/dev/termination-log")
            != "/dev/termination-log"
        ):
            return "unknown", observed, None
        end = statuses[0].get("state", {}).get("terminated", {})
        try:
            result = json.loads(end.get("message", ""))
            if (
                end.get("exitCode") == 0
                and isinstance(result, dict)
                and result.get("binding")
                == body["metadata"]["annotations"]["arc.io/spec"]
            ):
                if container["args"][0] == "mounted-v1":
                    if set(result) != {"binding", "result", "size"}:
                        return "unknown", observed, None
                    return "completed", observed, result
                if container["name"] == "agent" and "payload_sha256" in result:
                    try:
                        result = session.recover(result, self.payload(pod))
                    except (OSError, ValueError, TypeError, RecursionError):
                        if result.get("state") == "finished":
                            result["state"] = "failed"
                        result.pop("value", None)
                        result["diagnostic"] = ["unavailable_agent_payload"]
                result.update(job_uid=observed, pod_uid=pod["metadata"]["uid"])
                return "completed", observed, result
        except (ValueError, TypeError):
            pass
        return "unknown", observed, None


def refresh_job(image, operation, *, catalog=False):
    mode = "models-v1" if catalog else "refresh-v1"
    job = template(image, dict(role="worker", operation=operation, timeout=60))
    key = digest(encode([mode, operation, image]))
    job["metadata"]["name"] = ("arc-models-" if catalog else "arc-refresh-") + operation
    job["metadata"]["annotations"]["arc.io/spec"] = key
    job["spec"]["activeDeadlineSeconds"] = 120
    c = job["spec"]["template"]["spec"]["containers"][0]
    c["args"] = [mode, key]
    for k in ("procMount", "seccompProfile", "appArmorProfile"):
        del c["securityContext"][k]
    return job
