"""Sealed synthetic evaluator. Never import or execute the submitted files.

Build this example with the repository root as the context. A product evaluator must
supply its own pinned baselines, reviewed scopes, criteria and independent tests.
"""

import base64
import bisect
import hashlib
import json
import random
import secrets
import sys
import time
import zlib
from pathlib import Path

# The evaluator image, never the request, defines all acceptable outputs.
FIXTURES = (
    (["lookup.txt"], {"lookup.txt": "linear\n"}, {"lookup.txt": "indexed\n"}),
    (
        ["lookup.txt", "src/"],
        {"lookup.txt": "linear\n", "src/scan.txt": "scan\n"},
        {"lookup.txt": "indexed\n", "src/index.txt": "index\n"},
    ),
)


def lookup_errors(kind, rows):
    if kind == "linear":
        contains = rows.__contains__
    elif kind == "indexed":
        index = set(rows)
        contains = index.__contains__
    elif kind == "sorted-only":

        def contains(x):
            i = bisect.bisect_left(rows, x)
            return i < len(rows) and rows[i] == x
    else:
        raise ValueError("unknown synthetic implementation")
    return sum(contains(x) != (x in rows) for x in range(-1, len(rows) + 1))


def measure(req):
    # Only sealed, built-in algorithms. No submitted source runs in the grader.
    start = time.process_time_ns()
    method = req["measurement"]
    size = method["size"]
    if (
        set(method) != {"family", "size", "implementation_digest"}
        or method["family"] != "lookup.workload.v1"
        or type(size) is not int
        or not 8 <= size <= 256
        or req["files"] != {"lookup.txt": "linear\n"}
        or req["paths"] != ["lookup.txt"]
        or set(req["changes"]) != {"lookup.txt"}
    ):
        raise ValueError("unsupported measurement")
    impl = dict(base=req["base"], changes=req["changes"])
    raw = json.dumps(impl, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(raw).hexdigest() != method["implementation_digest"]:
        raise ValueError("changed implementation")
    if req["changes"]["lookup.txt"] not in ("indexed\n", "sorted-only\n"):
        raise ValueError("unknown synthetic implementation")
    kind = req["changes"]["lookup.txt"].strip()
    ordered = list(range(size))
    shuffled = list(reversed(ordered))
    random.Random(1729).shuffle(shuffled)
    # Guarantee a counterexample for bisection independently of the shuffle.
    i = shuffled.index(0)
    shuffled[i], shuffled[-1] = shuffled[-1], shuffled[i]
    # A fresh control partition is chosen after the runner and recipe are fixed.
    # Keep the replay seed in the private receipt, outside graph summaries.
    seed = secrets.randbits(63)
    held = [i // 2 for i in range(size)]
    random.Random(seed).shuffle(held)
    held = [x for x in held if x] + [0, 0]
    first = lookup_errors(kind, shuffled)
    return dict(
        size=size,
        samples=size + 2,
        baseline_errors=lookup_errors("linear", shuffled),
        seed=seed,
        holdout_good=lookup_errors("indexed", held),
        holdout_broken=lookup_errors("sorted-only", held),
        replay_errors=lookup_errors(kind, shuffled),
        candidate_errors=first,
        reference_errors=lookup_errors(kind, ordered),
        good_errors=lookup_errors("indexed", shuffled),
        broken_errors=lookup_errors("sorted-only", shuffled),
        cpu_ns=time.process_time_ns() - start,
    )


def grade(raw, mounted=False):
    if len(raw) > ((32 << 20) if mounted else 90000):
        raise ValueError("oversized argument")
    if not raw.startswith(b"{"):
        decoder = zlib.decompressobj()
        raw = decoder.decompress(raw, (12 << 20) + 1)
        if not decoder.eof or decoder.unused_data or len(raw) > 12 << 20:
            raise ValueError("invalid compressed grade request")
    req = json.loads(raw)
    diagnostic = mounted and isinstance(req, dict) and "measurement" in req
    if (
        json.dumps(req, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        != raw
        or not isinstance(req, dict)
        or set(req)
        != {
            "operation",
            "role",
            "package",
            "base",
            "files",
            "changes",
            "paths",
            "criteria",
        }
        | ({"measurement"} if diagnostic else set())
        or req["role"] != "grade"
        or req["criteria"] != {}
        or not isinstance(req["changes"], dict)
    ):
        raise ValueError("invalid grading request")
    if diagnostic:
        return dict(
            operation=req["operation"],
            role="grade",
            binding=hashlib.sha256(raw).hexdigest(),
            verdict="measured",
            evidence=measure(req),
        )
    for paths, baseline, expected in FIXTURES:
        if req["paths"] == paths and req["files"] == baseline:
            break
    else:
        raise ValueError("unknown baseline or scope")

    candidate = baseline.copy()
    for path, text in req["changes"].items():
        # Independently restrict even additions to the sealed fixture inventory.
        if path not in baseline and path not in expected:
            raise ValueError("unexpected candidate path")
        if text is None and path in baseline:
            del candidate[path]
        elif isinstance(text, str) and "\0" not in text:
            candidate[path] = text
        else:
            raise ValueError("invalid candidate content")
    passed = candidate == expected
    return dict(
        operation=req["operation"],
        role="grade",
        binding=hashlib.sha256(raw).hexdigest(),
        verdict="passed" if passed else "failed",
        evidence={"indexed": passed, "checked_files": len(candidate)},
    )


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "mounted-v1":
        sys.path.insert(0, "/opt/arc")
        from arc_lab.controller import mounted

        mounted.isolate_network()
        key = sys.argv[2]
        request = mounted.read(key, ("grade",))
        result = grade(mounted.ws.encode(request), mounted=True)
        Path("/dev/termination-log").write_bytes(mounted.write(key, result))
        sys.exit(0)
    raw = base64.b64decode(sys.argv[1], validate=True)
    Path("/dev/termination-log").write_text(json.dumps(grade(raw)))
