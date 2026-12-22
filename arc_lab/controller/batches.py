"""Explicit independent seed batches. Never infer how to split a project benchmark."""

import json

from . import handoff
from .workspace import digest, encode, require


def validate(policy):
    if "seed_batches" not in policy:
        return
    parts = policy["seed_batches"]
    limits = policy.get("resources", {})
    require(policy.get("transport") == "mounted-v1" and limits.get("gpu_count") == 1)
    require(not policy.get("overlap_evaluation"))
    require(isinstance(parts, list) and 2 <= len(parts) <= 16)
    seen = set()
    for seeds in parts:
        require(isinstance(seeds, list) and 1 <= len(seeds) <= 64)
        for seed in seeds:
            require(type(seed) is int and 0 <= seed < 2**32 and seed not in seen)
            seen.add(seed)


def request(original, parts, index):
    inputs = {k: v for k, v in original.items() if k != "seed_batch"}
    plan = digest(encode(dict(inputs=inputs, parts=parts)))
    return dict(
        inputs,
        seed_batch=dict(
            part=index + 1, total=len(parts), seeds=parts[index], plan=plan
        ),
    )


def accept(db, packet, parts, result):
    """Verify the entire immutable prefix before issuing the next batch."""
    part = packet["seed_batch"]["part"]
    require(type(part) is int and 1 <= part <= len(parts))
    records = db.execute(
        """SELECT part,manifest,result,job_uid FROM arc_workspace
        WHERE operation=%s AND role='grade' AND state='collected' ORDER BY part""",
        (packet["operation"],),
    ).fetchall()
    require(len(records) == part)
    reports = []
    for i, row in enumerate(records):
        expected = request(packet, parts, i)
        record = json.loads(handoff.read(db, row["result"]))
        require(row["part"] == i + 1 and row["job_uid"])
        require(
            record["role"] == "grade" and record["operation"] == packet["operation"]
        )
        require(
            record["binding"] == digest(encode(expected))
            and record["verdict"] == "measured"
        )
        evidence = record["evidence"]
        require(
            isinstance(evidence, dict)
            and encode(evidence.get("seed_batch")) == encode(expected["seed_batch"])
        )
        values = evidence.get("measurements")
        require(isinstance(values, list) and len(encode(evidence)) <= 512 * 1024)
        require(all(isinstance(row, dict) and len(row) > 1 for row in values))
        require(encode([row.get("seed") for row in values]) == encode(parts[i]))
        reports.append(
            dict(
                part=i + 1,
                job_uid=str(row["job_uid"]),
                manifest=row["manifest"],
                result=row["result"],
                evidence=evidence,
            )
        )
    require(encode(record) == encode(result) and encode(packet) == encode(expected))
    if part < len(parts):
        return request(packet, parts, part), None
    return None, dict(
        result, evidence=dict(profile="batched-measurement", batches=reports)
    )
