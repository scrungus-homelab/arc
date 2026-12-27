"""Private controller exec adapter. The server does not expose this RPC over HTTP."""

import json
import os
import sys

from . import chat, data_jobs, source_access, storage


def handle(db, msg):
    if (
        msg["base"] != os.environ["ARC_SUBSCRIPTION_IMAGE"]
        or msg["stack"] != chat.audience()
    ):
        raise PermissionError
    if msg["action"] == "next":
        row = db.execute("""SELECT j.request, coalesce(j.instruction,m.body) AS body FROM arc_dataset_job j
            LEFT JOIN arc_message m ON j.request=m.request WHERE j.state='queued'
            OR j.state='reading' AND j.expires<clock_timestamp()
            ORDER BY j.created LIMIT 1""").fetchone()
        if row:
            match = source_access._INSTRUCTION.match(row["body"])
            return dict(
                request=str(row["request"]),
                host=match["host"].strip("[]"),
                port=int(match["port"]),
            )
    elif msg["action"] == "claim":
        return data_jobs.claim(db, msg["status"], msg["request"])
    elif msg["action"] == "finish":
        return data_jobs.finish(db, msg["status"], msg["result"])
    else:
        raise ValueError


if __name__ == "__main__":
    try:
        with storage.connect() as db:
            result = handle(db, json.load(sys.stdin))
        json.dump(result, sys.stdout)
    except Exception:
        sys.exit(1)
