"""Pinned subscription Job entrypoint. Only bounded structured output leaves the Job."""

import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, "/opt/arc")
from arc_lab.controller import session

payload = base64.b64decode(sys.argv[1], validate=True)
spec = json.loads(payload)
if session.encode(spec) != payload:
    raise ValueError("non-canonical turn")
session.ENV["HTTPS_PROXY"] = "http://arc-provider:3128"
if spec == {"probe": "diagnostics"}:
    from diagnostics import check

    record = check()
else:
    record = session.execute(spec)
if len(session.encode(record)) > 3800:
    record.pop("value", None)
    record["state"] = "failed"
Path("/dev/termination-log").write_bytes(session.encode(record))
