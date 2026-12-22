"""Deterministic rehearsal launcher. No provider, credentials or model tools."""

import sys
from pathlib import Path

sys.path.insert(0, "/opt/arc")
from arc_lab.controller import mounted as m

mode, key = sys.argv[1:]
m.ws.require(mode == "mounted-v1")
req = m.read(key, ("mastermind", "worker"))
role = req["role"]
binding = m.ws.digest(m.ws.encode(req))
record = dict(
    operation=req["operation"],
    role=role,
    manifest=key,
    binding=binding,
    input_tokens=2,
    output_tokens=1,
    receipt=binding,
    state="finished",
    synthetic=True,
)
if role == "mastermind":
    (m.HANDOFF / "sample.bin").write_bytes(bytes(range(256)))
    record.update(
        attachments=m.attachments(),
        value=dict(
            report="try indexing",
            actions=[dict(kind="investigation", title="index", body="try indexing")],
        ),
    )
else:
    m.ws.require(
        (m.INPUT / "tree/artifacts/sample.bin").read_bytes() == bytes(range(256))
    )
    record["value"] = dict(report="indexed", changes={"lookup.txt": "indexed\n"})
Path("/dev/termination-log").write_bytes(m.write(key, record))
