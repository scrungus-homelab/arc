"""Rehearse both policies with temporary names and server-side dry-run requests."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4
import yaml


def kube(*args, obj=None, deny=False):
    result = subprocess.run(
        ["kubectl", *args],
        capture_output=True,
        input=json.dumps(obj).encode() if obj else None,
    )
    if deny:
        if result.returncode == 0 or b"ValidatingAdmissionPolicy" not in result.stderr:
            raise RuntimeError(
                "expected policy rejection: " + result.stderr.decode()[:500]
            )
    elif result.returncode:
        raise RuntimeError(result.stderr.decode()[:700])
    return result.stdout


def main(render, record):
    prefix = "envtest-" + uuid4().hex[:10]
    ns = prefix + "-inference"
    scheduler = "system:serviceaccount:" + prefix + "-controller:arc-scheduler"
    docs = list(yaml.safe_load_all(Path(render).read_text()))
    info = json.loads(Path(record).read_text().splitlines()[-1])
    job = info["job"]
    name = job["metadata"]["name"]
    value = info["grants"][name]
    resources = []
    kube("create", "namespace", ns)
    try:
        kube("label", "namespace", ns, "pod-security.kubernetes.io/enforce=privileged")
        kube(
            "-n",
            ns,
            "create",
            "role",
            "trial",
            "--verb=create",
            "--resource=jobs.batch",
        )
        kube(
            "-n",
            ns,
            "create",
            "rolebinding",
            "trial",
            "--role=trial",
            "--user=" + scheduler,
        )
        for doc in docs:
            if (
                not doc
                or doc["kind"]
                not in ("ValidatingAdmissionPolicy", "ValidatingAdmissionPolicyBinding")
                or doc["metadata"]["name"]
                not in ("arc-subscription-jobs", "arc-subscription-pods")
            ):
                continue
            raw = (
                json.dumps(doc)
                .replace("arc-subscription-jobs", prefix + "-jobs")
                .replace("arc-subscription-pods", prefix + "-pods")
                .replace("arc-inference", ns)
                .replace("arc-controller", prefix + "-controller")
                .replace("arc-evaluation", prefix + "-evaluation")
            )
            doc = json.loads(raw)
            if doc["kind"].endswith("Binding"):
                doc["spec"]["matchResources"] = {
                    "namespaceSelector": {
                        "matchLabels": {"kubernetes.io/metadata.name": ns}
                    }
                }
            kube("create", "-f", "-", obj=doc)
            resources.append((doc["kind"], doc["metadata"]["name"]))
        assert len(resources) == 4
        time.sleep(3)
        for kind, n in resources:
            if kind == "ValidatingAdmissionPolicy":
                status = json.loads(kube("get", kind, n, "-o", "json"))["status"]
                if status.get("typeChecking", {}).get("expressionWarnings"):
                    print(status["typeChecking"]["expressionWarnings"][:1])
        pod = deepcopy(job["spec"]["template"])
        pod.update(apiVersion="v1", kind="Pod")
        uid = str(uuid4())
        pod["metadata"].update(
            name=name + "-trial",
            ownerReferences=[
                dict(
                    kind="Job",
                    apiVersion="batch/v1",
                    name=name,
                    uid=uid,
                    controller=True,
                )
            ],
        )
        pod["metadata"]["labels"].update(
            {
                "batch.kubernetes.io/job-name": name,
                "batch.kubernetes.io/controller-uid": uid,
            }
        )

        def test(obj, deny=False):
            user = (
                scheduler
                if obj["kind"] == "Job"
                else "system:serviceaccount:kube-system:job-controller"
            )
            kube(
                "-n",
                ns,
                "create",
                "--dry-run=server",
                "--as=" + user,
                "-f",
                "-",
                obj=obj,
                deny=deny,
            )

        test(job, True)
        kube("annotate", "namespace", ns, "environments.arc.lab/" + name + "=" + value)
        time.sleep(2)
        for obj in (job, pod):
            test(obj)
            for field in ("image", "manifest", "claim"):
                bad = deepcopy(obj)
                spec = (
                    bad["spec"]
                    if bad["kind"] == "Pod"
                    else bad["spec"]["template"]["spec"]
                )
                if field == "claim":
                    spec["volumes"][3]["persistentVolumeClaim"]["claimName"] = (
                        "w-" + str(uuid4())
                    )
                elif field == "manifest":
                    spec["containers"][0]["args"][1] = "e" * 64
                else:
                    spec["containers"][0]["image"] = (
                        info["image"].split("@")[0] + "@sha256:" + "d" * 64
                    )
                test(bad, True)
        print(
            "Job and Pod grants passed. Missing grant, wrong manifest, claim and image denied."
        )
    finally:
        for kind, n in reversed(resources):
            kube("delete", kind, n, "--wait=false")
        kube("delete", "namespace", ns, "--wait=false")


if __name__ == "__main__":
    main(*sys.argv[1:])
