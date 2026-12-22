"""Pinned Kubernetes Jobs for subscription turns and credential-free evaluation."""

import base64
import json
import re
import urllib.request

from . import session
from .native import matches
from .storage import digest, encode
from .jobs import AgentJobs, SERVICE


def template(image, request):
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
    argument = session.request_bytes(raw) if agent else raw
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
            dict(name=n, emptyDir=dict(sizeLimit="16Mi" if agent else "8Gi"))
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
    return dict(
        apiVersion="batch/v1",
        kind="Job",
        metadata=dict(
            name="arc-" + role + "-" + request["operation"],
            annotations={"arc.io/spec": digest(raw)},
        ),
        spec=dict(
            backoffLimit=0,
            activeDeadlineSeconds=max(420, request["timeout"] + 70) if agent else 7200,
            ttlSecondsAfterFinished=86400,
            template=dict(metadata=dict(labels={"app": "arc-" + prefix}), spec=pod),
        ),
    )


class Runtime(AgentJobs):
    def __init__(self, tls, namespace):
        self.tls, self.namespace = tls, namespace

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
        if not matches(job, body):
            return "unknown", uid, None
        observed = job["metadata"]["uid"]
        if uid and observed != uid:
            return "unknown", uid, None
        conditions = {
            item["type"]
            for item in job.get("status", {}).get("conditions", [])
            if item.get("status") == "True"
        }
        if "Failed" in conditions:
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
