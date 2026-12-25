"""Reviewed evaluator limits and the homelab GRM submission contract."""
import os

from .workspace import require

DEFAULT = dict(
    cpu_milli=4000,
    memory_mib=8192,
    scratch_mib=8192,
    gpu_count=0,
    vram_mib=0,
    priority="normal",
    deadline=7200,
    concurrency=1,
)
DEVICE = "nvidia.com/gpu"


def reviewed(settings):
    require(isinstance(settings, dict) and settings.keys() <= DEFAULT.keys())
    values = {**DEFAULT, **settings}
    for k, lo, hi in (
        ("cpu_milli", 50, 4000),
        ("memory_mib", 96, 8192),
        ("scratch_mib", 16, 8192),
        ("gpu_count", 0, 1),
        ("deadline", 1, 7200),
        ("concurrency", 1, 1),
        ("vram_mib", 0, 10746),
    ):
        require(type(values[k]) is int and lo <= values[k] <= hi)
    require(values["priority"] in ("low", "normal", "high"))
    if values["gpu_count"]:
        require(values["vram_mib"] > 0 and values["deadline"] <= 300)
    else:
        require(values["vram_mib"] == 0 and values["priority"] == "normal")
    return values


def quantity(n):
    return f"{n // 1024}Gi" if n % 1024 == 0 else f"{n}Mi"


def configure(job, settings):
    limits = reviewed(settings)
    spec = job["spec"]
    pod = spec["template"]["spec"]
    c = pod["containers"][0]
    require(c["name"] == "evaluator" and c["args"][0] == "mounted-v1")
    cpu = limits["cpu_milli"]
    c["resources"]["limits"].update(
        cpu=str(cpu // 1000) if cpu % 1000 == 0 else f"{cpu}m",
        memory=quantity(limits["memory_mib"]),
    )
    for v in pod["volumes"]:
        if v["name"] in ("tmp", "work"):
            v["emptyDir"]["sizeLimit"] = quantity(limits["scratch_mib"])
    spec["activeDeadlineSeconds"] = limits["deadline"]
    if limits["gpu_count"]:
        meta = job["metadata"]
        meta["namespace"] = "gpu-batch"
        meta["labels"] = {"gpu.homelab/managed": "true", "arc.io/owned": "true"}
        meta["annotations"].update(
            {
                "gpu.homelab/vram-mib": str(limits["vram_mib"]),
                "gpu.homelab/priority": limits["priority"],
            }
        )
        spec.update(
            suspend=True, parallelism=1, completions=1, ttlSecondsAfterFinished=3600
        )
        spec["template"]["metadata"]["labels"]["arc.io/owned"] = "true"
        pod["runtimeClassName"] = "nvidia"
        for field in ("requests", "limits"):
            c["resources"][field][DEVICE] = "1"
    return job


def expected(body, job):
    # Only GRM may release the suspension. Do not mutate the journaled template.
    if body.get("metadata", {}).get("namespace") != "gpu-batch" or not job:
        return body
    suspended = job.get("spec", {}).get("suspend")
    require(type(suspended) is bool and body["spec"]["suspend"] is True)
    return dict(body, spec=dict(body["spec"], suspend=suspended))


def phase(job):
    if not job:
        return "missing"
    status = job.get("status", {})
    if job["metadata"].get("deletionTimestamp") or status.get("terminating"):
        return "draining"
    for c in status.get("conditions", []):
        if c.get("status") == "True" and c.get("type") in ("Complete", "Failed"):
            return c["type"].lower()
    if job["spec"].get("suspend"):
        return "queued"
    return "running" if status.get("active") else "released"


def effective(policy, request):
    """Overrides can lower limits. Device class and VRAM estimate require review."""
    cap = reviewed(policy)
    adjustable = ("cpu_milli", "memory_mib", "scratch_mib", "deadline", "priority")
    require(isinstance(request, dict) and request.keys() <= set(adjustable))
    result = reviewed({**cap, **request})
    for key in adjustable[:-1]:
        require(result[key] <= cap[key])
    priorities = ("low", "normal", "high")
    require(priorities.index(result["priority"]) <= priorities.index(cap["priority"]))
    return result


def read_quota(namespace, name):
    import json
    import ssl
    import urllib.request

    from .jobs import SERVICE

    try:
        tls = ssl.create_default_context(cafile=str(SERVICE / "ca.crt"))
        url = f"https://kubernetes.default.svc/api/v1/namespaces/{namespace}/resourcequotas/{name}"
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": "Bearer " + (SERVICE / "token").read_text().strip()
            },
        )
        with urllib.request.urlopen(req, context=tls, timeout=3) as r:
            obj = json.load(r)
        require(
            obj["metadata"]["namespace"] == namespace
            and obj["metadata"]["name"] == name
        )
        require(obj["status"]["hard"] == obj["spec"]["hard"])
        return obj["status"]
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("cluster quota unavailable or not yet reconciled") from exc


def check_quota(limits):
    """Check hard single-task feasibility. Transient occupancy belongs to the scheduler."""
    import re
    from fractions import Fraction

    gpu = limits["gpu_count"]
    ns, name = (
        ("gpu-batch", "grm-one-worker") if gpu else (os.getenv("ARC_EVALUATION_NAMESPACE", "arc-evaluation"), "evaluation")
    )
    status = read_quota(ns, name)
    hard = status["hard"]

    def capacity(key, source=hard):
        value = re.fullmatch(
            r"([0-9]+)(m|Ki|Mi|Gi|Ti|K|M|G|T)?", str(source.get(key, ""))
        )
        if not value:
            raise ValueError("unsupported or missing cluster quota")
        units = {
            None: 1,
            "m": Fraction(1, 1000),
            "Ki": 2**10,
            "Mi": 2**20,
            "Gi": 2**30,
            "Ti": 2**40,
            "K": 10**3,
            "M": 10**6,
            "G": 10**9,
            "T": 10**12,
        }
        return int(value[1]) * units[value[2]]

    needs = {
        "pods": 1,
        "limits.cpu": max(Fraction(limits["cpu_milli"], 1000), 1),
        "limits.memory": max(limits["memory_mib"], 512) << 20,
    }
    if gpu:
        needs.update({"count/jobs.batch": 1, "requests." + DEVICE: 1})
    for key, amount in needs.items():
        if gpu and key.startswith("limits.") and key not in hard:
            continue
        if capacity(key) < amount:
            raise ValueError("cluster quota insufficient for " + key)
    used = status.get("used") or {}
    busy = any(key in used and key in hard and capacity(key) - capacity(key, used) < amount
               for key, amount in needs.items())
    return dict(namespace=ns, name=name, hard=hard, used=status.get("used"), busy=busy)
