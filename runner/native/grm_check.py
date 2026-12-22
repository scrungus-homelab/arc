"""Exercise GRM admission without scheduling work or using a campaign."""

import json
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from arc_lab.controller.live_jobs import template

row = dict(
    manifest="a" * 64,
    workspace=str(uuid.uuid4()),
    resources=dict(gpu_count=1, priority="low", deadline=120, vram_mib=512),
)
req = dict(operation=str(uuid.uuid4()), role="grade")
job = template(sys.argv[1], req, row)


def check(submission, allowed):
    run = subprocess.run(
        ["kubectl", "create", "--dry-run=server", "-n", "gpu-batch", "-f", "-"],
        input=json.dumps(submission),
        text=True,
        capture_output=True,
    )
    if (
        (run.returncode == 0) != allowed
        or not allowed
        and "grm" not in run.stderr.lower()
    ):
        raise RuntimeError(run.stderr[:300])


check(job, True)
job["spec"]["suspend"] = False
check(job, False)
job["spec"]["suspend"] = True
job["spec"]["activeDeadlineSeconds"] = 301
check(job, False)
job["spec"]["activeDeadlineSeconds"] = 120
job["metadata"]["annotations"]["gpu.homelab/vram-mib"] = "20000"
check(job, False)
print("GRM dry-run controls passed")
