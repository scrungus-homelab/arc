"""Sealed synthetic evaluator. Never import or execute the submitted files.

Build this example with the repository root as the context. A product evaluator must
supply its own pinned baselines, reviewed scopes, criteria and independent tests.
"""

import base64
import hashlib
import json
import sys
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


def grade(raw, mounted=False):
    if len(raw) > ((32 << 20) if mounted else 90000):
        raise ValueError("oversized argument")
    if not raw.startswith(b"{"):
        decoder = zlib.decompressobj()
        raw = decoder.decompress(raw, (12 << 20) + 1)
        if not decoder.eof or decoder.unused_data or len(raw) > 12 << 20:
            raise ValueError("invalid compressed grade request")
    req = json.loads(raw)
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
        or req["role"] != "grade"
        or req["criteria"] != {}
        or not isinstance(req["changes"], dict)
    ):
        raise ValueError("invalid grading request")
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
