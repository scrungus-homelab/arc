#!/usr/bin/env python3
"""Collect a time-limited debug archive for one authorised ARC workspace."""

import argparse
import contextlib
import datetime as dt
import gzip
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from arc_lab.controller.debug import clean

ROOT = Path.home() / ".local/state/arc/debug"
APPS = {
    "arc-subscription",
    "arc-evaluator",
    "arc-controller",
    "arc-provider",
    "arc-transfer",
}
NAMESPACE = re.compile(r"arc(?:-u[0-9a-f]{19})?-controller")


def prune(root):
    for path in root.glob("*.jsonl.gz"):
        if (
            re.fullmatch(r"arc-[a-f0-9]{32}\.jsonl\.gz", path.name)
            and not path.is_symlink()
            and path.is_file()
            and path.stat().st_mtime < time.time() - 7 * 86400
        ):
            path.unlink()


class Archive:
    def __init__(self, stream, limit):
        self.stream = stream
        self.remaining = limit
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.ready = threading.Event()

    def write(self, event):
        with self.lock:
            if self.stop.is_set():
                return
            line = (
                json.dumps(
                    {"recorded_ns": time.time_ns(), **event}, ensure_ascii=False
                ).encode()
                + b"\n"
            )
            if len(line) + 128 > self.remaining:
                line = b'{"source":"debug","event":"size_limit"}\n'
                self.stop.set()
            self.remaining -= len(line)
            try:
                self.stream.write(line)
                self.stream.flush()
            except OSError:
                self.stop.set()
                raise


def pods(namespace):
    selector = "app in (" + ",".join(sorted(APPS)) + ")"
    data = subprocess.check_output(
        ["kubectl", "-n", namespace, "get", "pods", "-l", selector, "-o", "json"],
        timeout=10,
    )
    return json.loads(data)["items"]


def summary(pod):
    meta, status = pod["metadata"], pod["status"]
    fields = {"name", "ready", "imageID", "restartCount", "containerID"}
    items = []
    for item in status.get("containerStatuses", []):
        state = item.get("state", {})
        items.append(
            {
                **{k: item[k] for k in fields if k in item},
                "state": {
                    k: {
                        f: v[f]
                        for f in ("reason", "exitCode", "startedAt", "finishedAt")
                        if f in v
                    }
                    for k, v in state.items()
                },
            }
        )
    return {
        "namespace": meta["namespace"],
        "pod": meta["name"],
        "uid": meta["uid"],
        "app": meta["labels"]["app"],
        "phase": status.get("phase"),
        "containers": items,
    }


def follow(cmd, archive, context, *, relay=False):
    with subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE if relay else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
    ) as process:

        def reader():
            try:
                for line in process.stdout:
                    if relay:
                        entry = json.loads(line)
                        archive.write(entry)
                        if entry == {"source": "debug", "event": "ready"}:
                            archive.ready.set()
                    else:
                        archive.write(
                            {
                                "source": "container",
                                **context,
                                "line": clean(line.decode(errors="replace").rstrip()),
                            }
                        )
                    if archive.stop.is_set():
                        return
            finally:
                if relay:
                    archive.stop.set()

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        while thread.is_alive() and not archive.stop.wait(0.2):
            pass
        if process.stdin:
            with contextlib.suppress(BrokenPipeError):
                process.stdin.close()
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=1)
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        thread.join(timeout=2)
        if process.returncode and not archive.stop.is_set():
            archive.write({"source": "debug", "event": "log_gap", **context})


def run(namespace, seconds, archive):
    if not NAMESPACE.fullmatch(namespace):
        raise ValueError("expected an ARC controller namespace")
    (controller,) = [
        p
        for p in pods(namespace)
        if p["metadata"]["labels"]["app"] == "arc-controller"
        and not p["metadata"].get("deletionTimestamp")
        and p["status"]["phase"] == "Running"
    ]
    start = (
        dt.datetime.now(dt.UTC)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )
    expiry = time.monotonic() + seconds
    archive.write(
        {
            "source": "debug",
            "event": "start",
            "namespace": namespace,
            "start": start,
            "seconds": seconds,
        }
    )
    target = controller["metadata"]["name"]
    proc = [
        "kubectl",
        "-n",
        namespace,
        "exec",
        "-i",
        target,
        "-c",
        "controller",
        "--",
        "python3",
        "-B",
        "-m",
        "arc_lab.controller.debug",
        "--debug",
        str(seconds),
    ]
    seen, readers = {}, {}
    relay = threading.Thread(
        target=follow, args=(proc, archive, {}), kwargs={"relay": True}, daemon=True
    )
    relay.start()
    try:
        while not archive.ready.wait(0.1):
            if (
                archive.stop.is_set()
                or not relay.is_alive()
                or time.monotonic() > expiry
            ):
                raise SystemExit(
                    "Debug relay did not start. Check operator access, revision and existing recorders."
                )
        print("Debug mode active", namespace, flush=True)
        while time.monotonic() < expiry and not archive.stop.is_set():
            for role in ("controller", "inference", "evaluation"):
                ns = namespace.removesuffix("controller") + role
                for pod in pods(ns):
                    info = summary(pod)
                    uid = info["uid"]
                    if seen.get(uid) != info:
                        archive.write({"source": "pod", **info})
                        seen[uid] = info
                    if info["app"] == "arc-subscription" and not info["pod"].startswith(
                        ("arc-chat-", "arc-worker-", "arc-mastermind-")
                    ):
                        continue  # Login, token refresh and model catalogue jobs.
                    for c in info["containers"]:
                        key = uid, c["name"], c["restartCount"]
                        if key in readers or "waiting" in c["state"]:
                            continue
                        context = {
                            "namespace": ns,
                            "pod": info["pod"],
                            "uid": uid,
                            "container": c["name"],
                            "restart": c["restartCount"],
                        }
                        cmd = [
                            "kubectl",
                            "-n",
                            ns,
                            "logs",
                            info["pod"],
                            "-c",
                            c["name"],
                            "--timestamps",
                            "--since-time=" + start,
                        ]
                        if "running" in c["state"]:
                            cmd.append("--follow")
                        thread = threading.Thread(
                            target=follow, args=(cmd, archive, context), daemon=True
                        )
                        readers[key] = thread
                        thread.start()
            archive.stop.wait(min(2, max(0, expiry - time.monotonic())))
    finally:
        archive.write({"source": "debug", "event": "stop"})
        archive.stop.set()
        relay.join(timeout=6)
        for t in readers.values():
            t.join(timeout=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--debug",
        action="store_true",
        required=True,
        help="start workspace-wide debug mode",
    )
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--seconds", type=int, default=900)
    parser.add_argument("--mib", type=int, default=256)
    args = parser.parse_args()
    if (
        not NAMESPACE.fullmatch(args.namespace)
        or not 1 <= args.seconds <= 3600
        or not 1 <= args.mib <= 1024
    ):
        parser.error("use an ARC controller namespace, 1–3600 seconds and 1–1024 MiB")
    os.umask(0o077)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (
        ROOT.is_symlink()
        or ROOT.stat().st_uid != os.getuid()
        or ROOT.stat().st_mode & 0o077
    ):
        parser.error("debug directory must be private to this operator")
    prune(ROOT)
    path = ROOT / f"arc-{secrets.token_hex(16)}.jsonl.gz"
    print("Private archive", path, flush=True)
    with gzip.open(path, "xb") as stream:
        archive = Archive(stream, args.mib << 20)
        with contextlib.suppress(KeyboardInterrupt):
            run(args.namespace, args.seconds, archive)


if __name__ == "__main__":
    main()
