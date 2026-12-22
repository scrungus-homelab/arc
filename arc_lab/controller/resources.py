"""Reviewed evaluator limits and the homelab GRM submission contract."""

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
