"""Operator-side dispatcher. Only trusted deployment pins can receive a channel."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import threading
import time

from .peer_shell import execute, image, routes, sandbox
from .service import targets


def serve_one(root, ns, base, cancelled):
    with subprocess.Popen(
        [
            "kubectl",
            "-n",
            ns,
            "exec",
            "-i",
            "deploy/arc-controller",
            "-c",
            "controller",
            "--",
            "python3",
            "-B",
            "-m",
            "arc_lab.controller.peer_relay",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as proc:
        try:
            while not cancelled.is_set():
                if select.select([proc.stdout], [], [], 1)[0]:
                    break
            else:
                return
            line = proc.stdout.readline((6 << 20) + 1)
            if not line:
                return
            if len(line) > 6 << 20 or not line.endswith(b"\n"):
                return
            request = json.loads(line)
            try:
                offline = request.get("purpose") == "product"
                destinations = None if offline else routes()
                target = image(root, ns, base, request)
                last = 0.0

                def alive():
                    nonlocal last
                    if cancelled.is_set() or select.select([proc.stdout], [], [], 0)[0]:
                        return False
                    if time.monotonic() - last > 1:
                        if not offline and destinations != routes():
                            return False
                        last = time.monotonic()
                    return True

                with sandbox(target, destinations) as name:
                    if not alive():
                        return
                    result = execute(name, request, alive)
            except Exception as exc:
                print("Campaign shell failed", ns, type(exc).__name__, flush=True)
                result = dict(
                    error="Campaign image or tailnet route unavailable. Verify effects before retrying."
                )
            proc.stdin.write(json.dumps(result).encode() + b"\n")
            proc.stdin.flush()
            proc.wait(timeout=4)
        finally:
            if proc.poll() is None:
                proc.kill()


def worker(root, ns, base, stop):
    while not stop.is_set():
        try:
            serve_one(root, ns, base, stop)
        except Exception as exc:
            print("Campaign relay closed", ns, type(exc).__name__, flush=True)
        stop.wait(0.3)


def main(root):
    os.umask(0o077)
    current = {}
    with ThreadPoolExecutor(max_workers=32) as pool:
        while True:
            try:
                active = set(targets())
            except Exception:
                active = set()
            for job in current.keys() - active:
                current.pop(job).set()
            for job in active - current.keys():
                current[job] = threading.Event()
                pool.submit(worker, root, *job, current[job])
            time.sleep(3)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
