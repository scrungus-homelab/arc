"""Explicit live check using the GRM repository's reviewed CUDA readback fixture."""

import copy
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from arc_lab.controller import resources


def run(*args, data=None):
    return subprocess.check_output(
        ["kubectl", "-n", "gpu-batch", *args],
        input=json.dumps(data).encode() if data else None,
        timeout=20,
    )


def get(name):
    result = run("get", "job", name, "--ignore-not-found", "-ojson")
    if not result:
        return None
    job = json.loads(result)
    if job["metadata"]["uid"] != owned[name]:
        raise RuntimeError("unexpected replacement")
    return job


def start(priority):
    body = copy.deepcopy(fixture)
    name = "arc-cuda-" + uuid.uuid4().hex[:16]
    meta = body["metadata"]
    meta.pop("generateName")
    meta["name"] = name
    meta["annotations"]["gpu.homelab/priority"] = priority
    body["spec"].update(activeDeadlineSeconds=90, ttlSecondsAfterFinished=180)
    if priority == "normal":
        body["spec"]["template"]["spec"]["containers"][0]["args"][0] += (
            "\nimport time; time.sleep(20)\n"
        )
    job = json.loads(run("create", "-f", "-", "-ojson", data=body))
    owned[name] = job["metadata"]["uid"]
    assert resources.phase(job) == "queued"
    print(name, owned[name], "queued", flush=True)
    return name


def await_phase(name, phase, seconds):
    end = time.monotonic() + seconds
    previous = None
    while time.monotonic() < end:
        job = get(name)
        now = resources.phase(job)
        if now != previous:
            print(name, now, flush=True)
            previous = now
        if now == phase:
            return
        if now in ("failed", "missing"):
            raise RuntimeError("job unavailable")
        time.sleep(1)
    raise TimeoutError(name)


def cancel(name):
    job = get(name)
    if job and resources.phase(job) == "queued":
        run("delete", "job", name, "--wait=true", "--timeout=15s")
        assert not json.loads(
            run(
                "get",
                "pods",
                "-l",
                "batch.kubernetes.io/controller-uid=" + owned[name],
                "-ojson",
            )
        )["items"]
        print(name, "cancelled without Pod", flush=True)


if __name__ == "__main__":
    fixture = yaml.safe_load(Path(sys.argv[1]).read_text())
    assert fixture["metadata"]["namespace"] == "gpu-batch" and sys.argv[2:] == [
        "--live"
    ]
    owned = {}
    try:
        first = start("normal")
        await_phase(first, "running", 100)
        second = start("low")
        cancelled = start("low")
        cancel(cancelled)
        assert resources.phase(get(second)) == "queued" and get(cancelled) is None
        await_phase(first, "complete", 95)
        await_phase(second, "complete", 110)
        for name in (first, second):
            assert run("logs", "job/" + name).strip() == b"Verified 67108864 bytes"
            print(name, "CUDA readback passed", flush=True)
    finally:
        for name in owned:
            cancel(name)
