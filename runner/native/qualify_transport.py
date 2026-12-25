"""Run via stdin in the scheduler Pod, only with an approved synthetic image."""

import os
import sys
import time
import urllib.error
import uuid

from arc_lab.controller.jobs import Kubernetes

from arc_lab.controller import live_jobs, mounted, resources
from arc_lab.controller import workspace as ws


def uid():
    return str(uuid.uuid4())


def wait_for(fn, seconds=100):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            result = fn()
            if result:
                return result
        except (ConnectionRefusedError, ConnectionResetError):
            pass
        time.sleep(1)
    raise TimeoutError("inspect the existing operation before any further work")


class Check:
    def __init__(self, rt, image, gpu):
        self.rt = rt
        self.io = rt.workspace
        self.mode = "gpu" if gpu else "cpu"
        op, wid = uid(), uid()
        policy = dict(
            cpu_milli=1000,
            memory_mib=512,
            scratch_mib=64,
            deadline=120,
            gpu_count=int(gpu),
            priority="low" if gpu else "normal",
            vram_mib=512 if gpu else 0,
        )
        resources.check_quota(resources.reviewed(policy))
        self.req = dict(
            role="grade",
            operation=op,
            base="1" * 40,
            package="2" * 40,
            mode=self.mode,
            files={"fixture": "synthetic"},
        )
        identity = dict(
            operation=op,
            attempt=uid(),
            workspace=wid,
            campaign="qualification",
            role="grade",
            parent=uid(),
            base=self.req["base"],
            main="3" * 40,
            package=self.req["package"],
            image=image,
            limit=1 << 20,
            expires=int(time.time()) + 900,
        )
        files = mounted.pack(self.req, {})
        raw = ws.seal(identity, files)
        self.row = dict(workspace=wid, manifest=ws.digest(raw), resources=policy)
        self.job = live_jobs.template(image, self.req, self.row)
        print(self.mode, op, wid, flush=True)
        self.claims = self.io.claims(self.row, True)
        wait_for(lambda: self.io.prepare(self.row, raw, files))
        if gpu:
            self.io.release_helpers(self.row)
        print(self.mode, "prepared", flush=True)

    def start(self):
        self.ident = self.rt.dispatch(self.job)
        ws.require(self.ident)
        print(self.mode, "submitted", self.ident, flush=True)

    def phase(self):
        obj = self.rt.request("/" + self.job["metadata"]["name"])
        ws.require(obj["metadata"]["uid"] == self.ident)
        phase = resources.phase(obj)
        if phase != getattr(self, "last", None):
            print(self.mode, phase, flush=True)
            self.last = phase
        ws.require(phase != "failed")
        return phase

    def finish(self):
        wait_for(lambda: self.phase() == "complete", 180)
        state, ident, header = self.rt.observe(self.job, self.ident)
        ws.require(state == "completed" and ident == self.ident)
        ws.require(self.io.claims(self.row, False) == self.claims)
        data = wait_for(lambda: self.io.collect(self.row))
        record = mounted.check_result(self.req, self.row["manifest"], header, data)
        self.io.acknowledge(self.row)
        evidence = record["evidence"]
        ws.require(evidence["mode"] == self.mode and evidence["seeds"] == [7, 42, 97])
        ws.require(
            evidence["digests"]
            == [
                ws.digest(i.to_bytes(4, "little") * (1 << 18))
                for i in evidence["seeds"]
            ]
        )
        print(self.mode, "verified", header["result"], flush=True)
        wait_for(lambda: not self.io.busy(self.row))
        if self.mode == "gpu":
            self.io.release_helpers(self.row)
        for prefix, ident in zip(("w-", "o-"), self.claims):
            self.io.api(
                "/" + prefix + self.row["workspace"],
                "DELETE",
                dict(
                    apiVersion="v1", kind="DeleteOptions", preconditions=dict(uid=ident)
                ),
            )
        return evidence


def main():
    ws.require(os.getenv("ARC_REPOSITORIES", "{}") == "{}" and not os.getenv("ARC_GIT_STACK"))
    ws.require(len(sys.argv) == 3 and sys.argv[2] in ("cpu", "gpu"))
    backend = Kubernetes().live
    cpu = Check(backend.evaluator, sys.argv[1], False)
    if sys.argv[2] == "gpu":
        gpu = Check(backend.gpu, sys.argv[1], True)
        gpu.start()
        wait_for(lambda: gpu.phase() == "running", 180)
        time.sleep(4)
    cpu.start()
    a = cpu.finish()
    if sys.argv[2] == "gpu":
        b = gpu.finish()
        ws.require(a["digests"] == b["digests"])
        ws.require(max(a["started"], b["started"]) < min(a["finished"], b["finished"]))
        print("CPU/GPU overlap and readback verified")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as error:
        print(error.code, error.read(600), file=sys.stderr)
        raise
