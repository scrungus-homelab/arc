"""Reconcile dedicated claims and trusted transfer Jobs without pod exec."""

import json
import os
import urllib.error
import urllib.request

from . import transfer
from .jobs import SERVICE
from .native import matches
from .workspace import encode, require


def helper(image, row, action):
    wid = str(row["workspace"])
    ro = action == "collect"
    volume = ("o-" if ro else "w-") + wid
    container = dict(
        image=image,
        name="transfer",
        command=["python3", "-B", "-m", "arc_lab.controller.transfer"],
        args=[action, wid, row["manifest"]],
        securityContext=dict(
            allowPrivilegeEscalation=False,
            readOnlyRootFilesystem=True,
            capabilities=dict(drop=["ALL"]),
        ),
        resources=dict(
            requests=dict(cpu="10m", memory="64Mi"),
            limits=dict(cpu="1", memory="512Mi"),
        ),
        volumeMounts=[
            dict(
                name="volume", mountPath="/volume", **({"readOnly": True} if ro else {})
            ),
            dict(name="tls", mountPath="/transfer-tls", readOnly=True),
        ],
    )
    spec = dict(
        containers=[container],
        restartPolicy="Never",
        enableServiceLinks=False,
        automountServiceAccountToken=False,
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
                name="volume",
                persistentVolumeClaim=dict(
                    claimName=volume, **({"readOnly": True} if ro else {})
                ),
            ),
            dict(
                name="tls",
                secret=dict(secretName="arc-transfer-tls" + os.getenv("ARC_TLS_SUFFIX", ""), defaultMode=0o440),
            ),
        ],
    )
    return dict(
        apiVersion="batch/v1",
        kind="Job",
        metadata=dict(name="arc-" + action + "-" + wid),
        spec=dict(
            backoffLimit=0,
            activeDeadlineSeconds=300,
            ttlSecondsAfterFinished=86400,
            template=dict(metadata=dict(labels={"app": "arc-transfer"}), spec=spec),
        ),
    )


class Volumes:
    def __init__(self, runtime):
        self.runtime = runtime

    def api(self, path, method="GET", body=None, resource="persistentvolumeclaims"):
        url = (
            f"https://kubernetes.default.svc/api/v1/namespaces/{self.runtime.namespace}/{resource}"
            + path
        )
        req = urllib.request.Request(
            url,
            method=method,
            data=encode(body) if body else None,
            headers={
                "Authorization": "Bearer " + (SERVICE / "token").read_text().strip(),
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(
                req, context=self.runtime.tls, timeout=5
            ) as res:
                return json.load(res)
        except urllib.error.HTTPError as exc:
            if (exc.code == 404 and method != "POST") or (
                exc.code == 409 and method == "POST"
            ):
                return None
            raise

    def claims(self, row, create):
        uids = []
        for prefix in ("w-", "o-"):
            name = prefix + str(row["workspace"])
            desired = dict(
                apiVersion="v1",
                kind="PersistentVolumeClaim",
                metadata=dict(
                    name=name, labels={"arc.io/workspace": str(row["workspace"])}
                ),
                spec=dict(
                    storageClassName=os.environ["ARC_WORKSPACE_STORAGE"],
                    accessModes=["ReadWriteOnce"],
                    volumeMode="Filesystem",
                    resources=dict(requests=dict(storage="64Mi")),
                ),
            )
            claim = self.api("/" + name)
            if not claim and create:
                claim = self.api("", "POST", desired) or self.api("/" + name)
            require(
                claim
                and matches(claim, desired)
                and not claim["metadata"].get("deletionTimestamp")
            )
            require(
                not any(
                    claim["spec"].get(k)
                    for k in ("dataSource", "dataSourceRef", "selector")
                )
            )
            uids.append(claim["metadata"]["uid"])
        return tuple(uids)

    def step(self, row, action, payload):
        rt = self.runtime
        expected = helper(os.environ["ARC_TRANSFER_IMAGE"], row, action)
        if rt.namespace == "gpu-batch":
            # GRM reserves all batch Jobs for one-GPU work. The transfer is
            # deliberately CPU-only and uses a bounded standalone Pod.
            pod_spec = expected["spec"]["template"]["spec"]
            pod_spec["activeDeadlineSeconds"] = 300
            name = expected["metadata"]["name"]
            desired = dict(
                apiVersion="v1",
                kind="Pod",
                metadata=dict(
                    name=name, labels={"app": "arc-transfer", "arc.io/owned": "true"}
                ),
                spec=pod_spec,
            )
            pod = rt.request("/" + name, pods=True)
            if not pod:
                if payload != b"stored":
                    rt.request(body=desired, pods=True)
                return None
            require(matches(pod, desired))
            phase = pod.get("status", {}).get("phase")
            require(phase != "Failed")
            if phase == "Succeeded":
                require(action == "prepare")
                return True
        else:
            job = rt.request("/" + expected["metadata"]["name"])
            if not job:
                if payload != b"stored":
                    rt.request(body=expected)
                return None
            require(matches(job, expected))
            status = job.get("status", {})
            require(not status.get("failed"))
            if status.get("succeeded") == 1:
                require(action == "prepare")
                return True
            pods = rt.pods(job["metadata"]["uid"])
            if not pods:
                return None
            require(len(pods) == 1)
            pod = pods[0]
            require(
                any(
                    o.get("controller") and o["uid"] == job["metadata"]["uid"]
                    for o in pod["metadata"]["ownerReferences"]
                )
            )
            require(matches(pod["spec"], expected["spec"]["template"]["spec"]))
        if pod.get("status", {}).get("phase") != "Running":
            return None
        reply = transfer.exchange(
            pod["status"]["podIP"],
            action,
            str(row["workspace"]),
            row["manifest"],
            payload,
        )
        return reply if action == "collect" else None

    def prepare(self, row, raw, files):
        return self.step(row, "prepare", transfer.packet(raw, files))

    def collect(self, row):
        return self.step(row, "collect", b"collect")

    def acknowledge(self, row):
        # A lost acknowledgement leaves an idle reader until its deadline.
        try:
            self.step(row, "collect", b"stored")
        except (OSError, ValueError):
            pass

    def release_helpers(self, row):
        for action in ("prepare", "collect"):
            name = "arc-" + action + "-" + str(row["workspace"])
            pod = self.runtime.request("/" + name, pods=True)
            if pod:
                require(pod["status"]["phase"] in ("Succeeded", "Failed"))
                require(pod["metadata"]["labels"].get("arc.io/owned") == "true")
                require(
                    pod["spec"]["containers"][0].get("args")
                    == [action, str(row["workspace"]), row["manifest"]]
                )
                self.api(
                    "/" + name,
                    "DELETE",
                    dict(
                        kind="DeleteOptions",
                        apiVersion="v1",
                        preconditions=dict(uid=pod["metadata"]["uid"]),
                    ),
                    resource="pods",
                )

    def busy(self, row):
        names = {prefix + str(row["workspace"]) for prefix in ("w-", "o-")}
        for pod in self.runtime.request(pods=True)["items"]:
            if pod.get("status", {}).get("phase") not in (
                "Succeeded",
                "Failed",
            ) and any(
                v.get("persistentVolumeClaim", {}).get("claimName") in names
                for v in pod["spec"].get("volumes", [])
            ):
                return True
        return False
