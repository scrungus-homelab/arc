"""Synthetic mounted check. Reads only a fixed seed fixture and never runs submitted code."""

import ctypes as c
import hashlib
import os
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, "/opt/arc")
from arc_lab.controller import mounted
from arc_lab.controller import workspace as ws


def samples(seeds, cuda):
    count = 1 << 18
    if cuda:
        lib = c.CDLL("libcuda.so.1")
        context = c.c_void_p()
        ptr = c.c_uint64()

        def call(fn, *args):
            ws.require(getattr(lib, fn)(*args) == 0)

        call("cuInit", 0)
        call("cuCtxCreate_v2", c.byref(context), 0, 0)
        call("cuMemAlloc_v2", c.byref(ptr), c.c_size_t(count * 4))
    results = []
    for seed in seeds:
        reference = seed.to_bytes(4, "little") * count
        if cuda:
            buf = c.create_string_buffer(len(reference))
            call("cuMemsetD32_v2", ptr, c.c_uint(seed), c.c_size_t(count))
            call("cuMemcpyDtoH_v2", buf, ptr, c.c_size_t(len(reference)))
            measured = buf.raw
        else:
            measured = bytes((c.c_uint32 * count)(*([seed] * count)))
        ws.require(measured == reference)
        results.append(hashlib.sha256(measured).hexdigest())
    if cuda:
        call("cuMemFree_v2", ptr)
        call("cuCtxDestroy_v2", context)
    return results


def main(key):
    mounted.isolate_network()
    request = mounted.read(key, ("grade",))
    ws.require(
        request["files"] == {"fixture": "synthetic"} and request["role"] == "grade"
    )
    ws.require(request["mode"] in ("cpu", "gpu"))
    ws.require(
        all(
            not Path(p).exists()
            for p in (
                "/profile",
                "/transfer-tls",
                "/var/run/secrets/kubernetes.io/serviceaccount/token",
            )
        )
    )
    ws.require(os.statvfs("/input").f_flag & os.ST_RDONLY)
    for family in (socket.AF_INET, socket.AF_INET6):
        for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
            try:
                socket.socket(family, kind).close()
            except PermissionError:
                continue
            raise RuntimeError("network socket permitted")
    cuda = request["mode"] == "gpu"
    started = time.time()
    if cuda:
        time.sleep(18)
    seeds = [7, 42, 97]
    evidence = dict(
        mode=request["mode"],
        started=started,
        seeds=seeds,
        digests=samples(seeds, cuda),
        finished=time.time(),
    )
    record = dict(
        operation=request["operation"],
        role="grade",
        binding=ws.digest(ws.encode(request)),
        verdict="measured",
        evidence=evidence,
    )
    Path("/dev/termination-log").write_bytes(mounted.write(key, record))


if __name__ == "__main__":
    ws.require(sys.argv[1] == "mounted-v1" and len(sys.argv) == 3)
    main(sys.argv[2])
