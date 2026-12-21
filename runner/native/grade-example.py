"""Synthetic contract example, never use this evaluator for a product."""

import base64
import hashlib
import json
import sys
from pathlib import Path

raw = base64.b64decode(sys.argv[1], validate=True)
req = json.loads(raw)
assert req["files"] == {"lookup.txt": "linear\n"} and req["path"] == "lookup.txt"
patch = req["patch"]
candidate = "linear\n".replace(patch["find"], patch["replace"], 1)
result = dict(
    operation=req["operation"],
    role="grade",
    binding=hashlib.sha256(raw).hexdigest(),
    verdict="passed" if candidate == "indexed\n" else "failed",
    evidence={"indexed": candidate == "indexed\n"},
)
Path("/dev/termination-log").write_text(json.dumps(result))
