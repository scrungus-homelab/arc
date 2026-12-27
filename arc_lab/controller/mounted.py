"""Mounted operation wire format. This module also runs in offline evaluator images."""

import base64
import ctypes as c
import errno
import json
import os
import socket
from contextlib import contextmanager
from pathlib import Path

from . import workspace as ws

INPUT = Path("/input")
OUTPUT = Path("/output")
HANDOFF = Path("/handoff")
MAX_INPUT = 32 << 20
MAX_OUTPUT = 12 << 20
MAX_HANDOFF = 4 << 20


def sources(request):
    if request["role"] == "grade":
        return request["files"]
    return request["packet"]["snapshot"]["files"]


def pack(request, artifacts):
    # Keep the snapshot in one place. Rehydrate only in the trusted entrypoint.
    data = json.loads(ws.encode(request))
    files = {"source/" + k: v.encode() for k, v in sources(data).items()}
    sources(data).clear()
    files["request.json"] = ws.encode(data)
    if artifacts:
        ws.require(request["role"] == "worker")
        files.update({"artifacts/" + k: v for k, v in artifacts.items()})
    return files


def unpack(files):
    data = json.loads(files["request.json"])
    ws.require(ws.encode(data) == files["request.json"] and sources(data) == {})
    sources(data).update(
        {k[7:]: v.decode() for k, v in files.items() if k.startswith("source/")}
    )
    return data


def read(key, roles):
    manifest = (INPUT / "manifest").read_bytes()
    meta = ws.open_manifest(manifest, key)
    ws.require(meta["role"] in roles and meta["limit"] <= MAX_INPUT)
    request = unpack(ws.verify(INPUT / "tree", manifest, key))
    ws.require(
        request["role"] == meta["role"] and request["operation"] == meta["operation"]
    )
    if request["role"] == "grade":
        ws.require(all(request[k] == meta[k] for k in ("base", "package")))
        if "prepared_input" in request:
            receipt = request["prepared_input"]
            ws.require(receipt["operation"] == request["operation"]
                       and receipt["package"] == request["package"]
                       and receipt["script"] == request["criteria"]["prepare_sha256"]
                       and ws.digest((INPUT / "tree/protected/input").read_bytes()) == receipt["digest"])
    else:
        snap = request["packet"]["snapshot"]
        ws.require(all(snap[k] == meta[k] for k in ("base", "main")))
    return request


def attachments(root=None):
    root = HANDOFF if root is None else root
    # Flat files only. Reject a whole handoff if any entry cannot be admitted.
    names = []
    total = 0
    with os.scandir(root) as entries:
        for entry in entries:
            ws.require(
                len(names) < 64 and ws.path_allowed("artifacts/" + entry.name, "worker")
            )
            total += entry.stat(follow_symlinks=False).st_size
            ws.require(total <= MAX_HANDOFF)
            names.append(entry.name)
    return {
        k: base64.b64encode(v).decode()
        for k, v in ws.collect(root, {k: MAX_HANDOFF for k in names}).items()
    }


def decode_artifacts(record):
    values = record.get("attachments", {})
    ws.require(isinstance(values, dict) and len(values) <= 64)
    result = {}
    total = 0
    for k, v in values.items():
        ws.require(
            isinstance(k, str)
            and "/" not in k
            and ws.path_allowed("artifacts/" + k, "worker")
        )
        ws.require(isinstance(v, str))
        result[k] = base64.b64decode(v, validate=True)
        total += len(result[k])
        ws.require(total <= MAX_HANDOFF)
    return result


def write(key, record):
    data = ws.encode(record)
    if len(data) > MAX_OUTPUT:
        from .research_steps import without_steps

        data = ws.encode(without_steps(record))
    ws.require(len(data) <= MAX_OUTPUT)
    with (OUTPUT / "result").open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return ws.encode(dict(binding=key, result=ws.digest(data), size=len(data)))


def check_result(request, key, header, data):
    ws.require(
        len(data) <= MAX_OUTPUT
        and header == dict(binding=key, result=ws.digest(data), size=len(data))
    )
    record = json.loads(data)
    ws.require(isinstance(record, dict) and ws.encode(record) == data)
    ws.require(record.get("binding") == ws.digest(ws.encode(request)))
    ws.require(all(record.get(k) == request[k] for k in ("operation", "role")))
    if "attachments" in record:
        ws.require(request["role"] == "mastermind")
        decode_artifacts(record)
    return record


def single_file(request, path):
    """Adapter for reviewed evaluators that allow one text substitution."""
    ws.require(request["role"] == "grade" and request["paths"] == [path])
    ws.require(set(request["files"]) == {path} and set(request["changes"]) == {path})
    before = request["files"][path]
    after = request["changes"][path]
    ws.require(all(isinstance(x, str) and x and "\0" not in x for x in (before, after)))
    ws.require(before != after)
    return dict(request, path=path, patch=dict(find=before, replace=after))


@contextmanager
def private_output():
    """Silence child process output, including subprocesses inheriting stderr."""
    saved = [os.dup(fd) for fd in (1, 2)]
    try:
        with open(os.devnull, "wb") as sink:
            for fd in (1, 2):
                os.dup2(sink.fileno(), fd)
            yield
    except Exception:
        raise SystemExit(1) from None
    finally:
        for fd, duplicate in enumerate(saved, 1):
            os.dup2(duplicate, fd)
            os.close(duplicate)


def isolate_network():
    """Constrain the dedicated Linux evaluator and descendants before reading input.

    Node-local traffic can escape CNI policy. Keep local IPC for CUDA, reject
    network sockets and asynchronous socket creation. Require thread sync.
    """
    lib = c.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = c.c_void_p
    context = c.c_void_p(lib.seccomp_init(0x7FFF0000))  # SCMP_ACT_ALLOW
    ws.require(context.value)

    class Comparison(c.Structure):
        _fields_ = [
            ("arg", c.c_uint),
            ("op", c.c_int),
            ("value", c.c_uint64),
            ("mask", c.c_uint64),
        ]

    try:
        ws.require(lib.seccomp_attr_set(context, 4, 1) == 0)  # CTL_TSYNC
        domain = Comparison(0, 1, socket.AF_UNIX, 0)  # SCMP_CMP_NE
        deny = 0x00050000 | errno.EPERM
        for name in (b"socket", b"socketpair", b"io_uring_setup"):
            number = lib.seccomp_syscall_resolve_name(name)
            ws.require(number >= 0)
            arg = None if name == b"io_uring_setup" else c.byref(domain)
            ws.require(
                lib.seccomp_rule_add_array(
                    context, deny, number, int(arg is not None), arg
                )
                == 0
            )
        ws.require(lib.seccomp_load(context) == 0)
    finally:
        lib.seccomp_release(context)


@private_output()
def run_grade(key, path, grade):
    isolate_network()
    request = read(key, ("grade",))
    verdict, evidence = grade(single_file(request, path))
    record = dict(
        operation=request["operation"],
        role="grade",
        binding=ws.digest(ws.encode(request)),
        verdict=verdict,
        evidence=evidence,
    )
    Path("/dev/termination-log").write_bytes(write(key, record))
