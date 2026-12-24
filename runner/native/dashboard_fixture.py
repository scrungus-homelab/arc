"""Loopback HTTP fixture. Never run a scheduler or connect to a product database."""

import json
import os
import sys
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from test_live_controller import Research

from arc_lab.controller import server, storage


def main(port):
    if (
        os.getenv("ARC_TEST_POSTGRES") != "1"
        or not os.getenv("ARC_TEST_DATABASE_CONTAINER", "").startswith("arc-test-")
        or not os.environ["PGHOST"].startswith("/")
    ):
        raise RuntimeError("requires disposable local PostgreSQL fixture")
    fixture = Research()
    try:
        fixture.setUp()
        fixture.change("pause", revision=2)
        fixture.db.execute("""INSERT INTO arc_work(operation,campaign,generation,spec,state)
            SELECT gen_random_uuid(),'demo',1,'{"framework":"fixture"}','finished'
            FROM generate_series(1,51)""")
        fixture.db.execute("""INSERT INTO arc_audit(request,campaign,action,source,reason,changes)
            SELECT gen_random_uuid()::text,'demo','pause','test','history '||n,'{}'
            FROM generate_series(1,21) n""")
        from arc_lab.controller import graph

        sample = dict(
            profile="smoke",
            measurements=[
                dict(
                    baseline=[dict(seed=4, score=3), dict(seed=9, score=2)],
                    candidate=[dict(seed=9, score=6), dict(seed=4, score=8)],
                )
            ],
        )
        graph.node(
            fixture.db,
            "demo",
            "evaluation",
            "Synthetic comparison",
            json.dumps(sample),
            author="evaluator",
            status="measured",
            evidence=storage.store(fixture.db, storage.encode(sample)),
        )
        policy = dict(fixture.p, transport="mounted-v1", resources=dict(cpu_milli=500))
        os.environ.update(
            ARC_CAMPAIGNS=json.dumps({"demo": policy}),
            ARC_WORKSPACE_TRANSPORT="mounted-v1",
        )

        def connection():
            db = storage.connect()
            db.execute("SET search_path TO " + fixture.schema)
            return db

        observed = fixture.db.execute("SELECT now() AS stamp").fetchone()["stamp"]

        fixture.db.execute(
            """INSERT INTO arc_refresh(request,observed,source,job,status,updated)
               VALUES(gen_random_uuid(),%s,'automatic','{}','unavailable',
                      now()-interval '6 minutes')""",
            (observed,),
        )

        def session_view(db):
            if (
                db.execute(
                    "SELECT revision FROM arc_campaign WHERE name='demo'"
                ).fetchone()["revision"]
                <= 3
            ):
                return dict(status="verified", action="Offline fixture")
            return dict(
                status="expired_session",
                action="Offline expiry",
                state="failed",
                campaign="demo",
                role="worker",
                updated=observed,
            )

        quota = {"hard": {"limits.cpu": "8", "limits.memory": "16Gi", "pods": "2"}}
        with (
            patch.object(server, "connect", connection),
            patch.object(server.capacity, "profile", session_view),
            patch("arc_lab.controller.resources.read_quota", return_value=quota),
            ThreadingHTTPServer(("127.0.0.1", port), server.Handler) as http,
        ):
            http.fixtures = False
            http.release = "offline-browser"
            http.origin = "http://127.0.0.1:" + str(port)
            http.timeout = 1
            http.tick = time.monotonic()
            print("Ready", flush=True)
            while time.monotonic() - http.tick < 150:
                http.handle_request()
                if (
                    fixture.db.execute(
                        "SELECT desired FROM arc_campaign WHERE name='demo'"
                    ).fetchone()["desired"]
                    == "stopped"
                ):
                    time.sleep(1)
                    break
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    main(int(sys.argv[1]))
