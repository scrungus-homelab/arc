import base64
import json
import os
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

import test_controller as base

from arc_lab.controller.mcp import registry


class ProductRoles(unittest.TestCase):
    def test_read_only(self):
        for role in (*registry.RESEARCH, "chat", "chat_knowledge"):
            self.assertFalse(registry.check(role, "data.read", {"name": "sample"}))
            for tool, args in [
                ("data.publish", {}),
                ("data.read", {"name": "sample", "campaign": "other"}),
            ]:
                with self.assertRaises(ValueError):
                    registry.check(role, tool, args)
        with self.assertRaises(ValueError):
            registry.check("chat_draft", "data.list", {})


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Products(unittest.TestCase):
    connection = base.Controller.connection
    change = base.Controller.change

    def setUp(self):
        from arc_lab.controller import products

        self.p = products
        base.Controller.setUp(self)
        self.change("create")
        self.change("create", name="other")
        self.rows = [{"target": "item" + str(i), "samples": i} for i in range(54)]

    def output(self, campaign="demo", rows=None):
        from arc_lab.controller import graph, storage

        op, attempt, parent = [uuid.uuid4() for _ in range(3)]
        db = self.db
        raw = storage.encode(self.rows if rows is None else rows)
        sha = storage.store(db, raw)
        db.execute(
            """INSERT INTO arc_work(operation,campaign,generation,spec,state,lane)
                    VALUES(%s,%s,1,'{"snapshot":{"base":"abc"}}','finished','worker')""",
            (op, campaign),
        )
        db.execute(
            """INSERT INTO arc_workspace(workspace,attempt,operation,role,parent,manifest,state) VALUES
                (gen_random_uuid(),%s,%s,'mastermind',NULL,%s,'allocated'),
                (gen_random_uuid(),%s,%s,'worker',%s,%s,'allocated')""",
            (parent, op, sha, attempt, op, parent, sha),
        )
        db.execute(
            """INSERT INTO arc_mcp_turn(attempt,token_hash,expires) VALUES(%s,%s,now())""",
            (attempt, str(attempt)),
        )
        investigation = graph.node(
            db, campaign, "investigation", "Work", "", author="mastermind"
        )
        report = graph.node(
            db,
            campaign,
            "report",
            "Report",
            "",
            operation=op,
            author="worker",
            status="finished",
        )
        from arc_lab.controller.mcp import artifacts

        artifacts.upload(
            db,
            {
                "role": "worker",
                "campaign": campaign,
                "attempt": attempt,
                "investigation": investigation,
            },
            {"results.json": base64.b64encode(raw).decode()},
        )
        db.execute(
            """UPDATE arc_workspace SET state='collected',claim_uid=gen_random_uuid(),
                    output_uid=gen_random_uuid(),job_uid=gen_random_uuid(),result=manifest WHERE attempt=%s""",
            (attempt,),
        )
        artifacts.publish(db, op, report)
        output = artifacts.page(db, campaign, {"report_id": report})["files"][0]["id"]
        return {
            "output_id": output,
            "name": "sample",
            "expected_latest": 0,
            "schema_version": 1,
            "key": ["target"],
            "columns": [
                {"name": "target", "type": "string"},
                {"name": "samples", "type": "integer"},
            ],
        }

    def get(self, tool="read", campaign="demo", **args):
        return self.p.dashboard(
            self.db, dict(campaign=campaign, tool="data." + tool, name="sample", **args)
        )

    def publish(self, spec):
        review = self.p.publish(self.db, "demo", spec)["review"]
        return self.p.publish(self.db, "demo", spec, review)

    def test_lifecycle(self):
        from arc_lab.controller import graph, storage
        from arc_lab.controller.mcp import operations

        spec = self.output()
        other = self.output("other")
        db = self.db

        def state():
            return db.execute("""SELECT spent,approved,activity,revision,
            (SELECT count(*) FROM arc_artifact) blobs,(SELECT count(*) FROM arc_work) work,
            (SELECT count(*) FROM arc_node) nodes FROM arc_campaign WHERE name='demo'""").fetchone()

        before = state()
        review = self.p.publish(db, "demo", spec)
        with self.assertRaises(ValueError):
            self.p.publish(db, "demo", dict(spec, name="elsewhere"), review["review"])
        self.assertFalse(self.p.read(db, "demo", "data.list", {})["items"])
        receipt = self.publish(spec)
        self.assertEqual(receipt, self.publish(spec))
        self.assertEqual(state(), before)
        storage.migrate(db)
        with self.assertRaises(ValueError):
            graph.public_artifact(db, "demo", receipt["report"])
        with self.assertRaises(ValueError):
            self.p.publish(db, "demo", other)
        with self.assertRaises(ValueError):
            self.get(campaign="other")
        first = self.get()
        self.assertEqual(
            first,
            operations.invoke(
                db,
                {"role": "worker", "campaign": "demo"},
                "data.read",
                {"name": "sample"},
            ),
        )
        self.assertEqual(self.get("describe")["product"]["report"], receipt["report"])
        self.assertEqual(len(first["rows"]), 50)
        self.assertEqual(self.get(columns="target")["rows"][0], {"target": "item0"})
        second = dict(
            self.output(rows=[{"target": "item0", "samples": 7}]), expected_latest=1
        )
        current = self.publish(second)
        self.assertEqual(self.get()["version"], 2)
        self.assertEqual(
            self.get("compare", from_version="1", version="2")["rows"][0]["after"][
                "samples"
            ],
            7,
        )
        with self.assertRaises(ValueError):
            self.get(version="2", cursor=first["next_cursor"])
        page = self.get(version="1", cursor=first["next_cursor"])
        self.assertEqual(page["rows"], self.rows[50:])
        self.assertEqual(len(self.get("versions")["items"]), 2)
        with self.assertRaises(ValueError):
            self.publish(
                dict(
                    self.output(rows=[{"target": "a", "samples": True}]),
                    expected_latest=2,
                )
            )
        self.assertEqual(self.get()["version"], 2)
        self.p.revoke(db, "demo", "sample", current["receipt"])
        with self.assertRaises(ValueError):
            self.get(version="1", cursor=first["next_cursor"])
        self.assertFalse(self.p.read(db, "demo", "data.list", {})["items"])

    def test_conflicts(self):
        specs = [self.output(), self.output()]
        dbs = [self.connection(), self.connection()]

        def write(i):
            db = dbs[i]
            review = self.p.publish(db, "demo", specs[i])["review"]
            try:
                self.p.publish(db, "demo", specs[i], review)
                return True
            except ValueError as exc:
                self.assertIn("latest version changed", str(exc))
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(write, [0, 1])), 1)
        self.assertEqual(len(self.get("versions")["items"]), 1)

    def test_validation(self):
        spec = self.output()
        for raw in [
            b'[{"target":"bad","samples":1,"samples":2}]',
            b'[{"target":"bad","samples":NaN}]',
            b"[{}]",
            json.dumps(self.rows * 2).encode(),
        ]:
            with self.assertRaises(ValueError):
                self.p.table(raw, spec)
        self.publish(spec)
        updated = dict(self.output(), expected_latest=1, key=[])
        with self.assertRaisesRegex(ValueError, "incompatible"):
            self.publish(updated)
        self.publish(dict(updated, schema_version=2))
        with self.assertRaises(ValueError):
            self.get("compare", from_version="1", version="2")

    def test_operator_command_to_authenticated_dashboard(self):
        import subprocess
        import sys
        import tempfile
        import threading
        from http.client import HTTPConnection
        from pathlib import Path
        from unittest.mock import patch

        from arc_lab.controller import server

        with (
            tempfile.TemporaryDirectory() as root,
            patch.dict(
                os.environ,
                PGOPTIONS="-c search_path=" + self.schema,
                ARC_ROUTED="1",
                ARC_UPSTREAM="x" * 32,
            ),
        ):
            manifest = Path(root) / "table.json"
            manifest.write_text(json.dumps(self.output()))

            def cli(*args):
                return subprocess.check_output(
                    [
                        sys.executable,
                        "-m",
                        "arc_lab.controller.products",
                        "demo",
                        str(manifest),
                        *args,
                    ]
                )

            review = json.loads(cli())
            self.assertEqual(review["rows"], self.rows)
            receipt = json.loads(cli("--confirm", review["review"]))["receipt"]
            with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http:
                host, port = http.server_address
                http.origin = f"http://{host}:{port}"
                thread = threading.Thread(target=http.serve_forever, daemon=True)
                thread.start()

                def get(query, token="x" * 32):
                    conn = HTTPConnection(host, port, timeout=3)
                    try:
                        conn.request(
                            "GET",
                            "/research?campaign=demo&tool=data." + query,
                            headers={"X-ARC-Upstream": token},
                        )
                        response = conn.getresponse()
                        return response.status, json.loads(response.read())
                    finally:
                        conn.close()

                try:
                    self.assertEqual(get("list", "bad")[0], 403)
                    self.assertEqual(get("list")[1]["items"][0]["name"], "sample")
                    conn = HTTPConnection(host, port, timeout=3)
                    conn.request(
                        "POST",
                        "/research",
                        json.dumps(
                            dict(
                                tool="data.read",
                                campaign="demo",
                                name="sample",
                                filters=[dict(column="samples", op="eq", value=3)],
                            )
                        ),
                        headers={
                            "X-ARC-Upstream": "x" * 32,
                            "X-ARC-Control": "1",
                            "Content-Type": "application/json",
                            "Origin": http.origin,
                        },
                    )
                    response = conn.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(
                        json.loads(response.read())["rows"], [self.rows[3]]
                    )
                    conn.close()
                    query = "read&name=sample&version=1&columns=target"
                    self.assertEqual(get(query)[1]["rows"][0], {"target": "item0"})
                    self.assertEqual(get("publish&name=sample")[0], 400)
                    cli("--revoke", receipt)
                    self.assertEqual(get(query)[0], 400)
                finally:
                    http.shutdown()
                    thread.join()

    def test_delegated_mcp_release(self):
        from arc_lab.controller.mcp import api
        from arc_lab.controller.storage import digest, store

        db = self.db
        spec = self.output()
        review = self.p.publish(db, "demo", spec)["review"]
        token = "a" * 64
        op, attempt, job = [uuid.uuid4() for _ in range(3)]
        db.execute(
            "UPDATE arc_campaign SET desired='running',approved=revision,blockers='[]' WHERE name='demo'"
        )
        db.execute(
            """INSERT INTO arc_work(operation,campaign,generation,spec,state,lane)
                  SELECT %s,name,1,jsonb_build_object('revision',revision,'coordination','mcp-v1'),'submitted','mastermind' FROM arc_campaign WHERE name='demo'""",
            (op,),
        )
        db.execute(
            """INSERT INTO arc_workspace(workspace,attempt,operation,role,manifest,state,job_uid,claim_uid,output_uid)
                  VALUES(gen_random_uuid(),%s,%s,'mastermind',%s,'consuming',%s,gen_random_uuid(),gen_random_uuid())""",
            (attempt, op, store(db, b"manifest"), job),
        )
        db.execute(
            """INSERT INTO arc_turn(operation,role,slot,spec,job_uid,state) VALUES(%s,'mastermind','test','{}',%s,'submitted')""",
            (op, str(job)),
        )
        db.execute(
            "INSERT INTO arc_mcp_turn(attempt,token_hash,expires) VALUES(%s,%s,now()+interval '1 hour')",
            (attempt, digest(token.encode())),
        )

        def call(tool, **args):
            return api.call(db, token, {"name": "data." + tool, "arguments": args})

        self.assertIn("error", call("publish", review=review, request_id="a"))
        self.p.delegate(db, "demo", spec, review)
        self.assertFalse(self.p.pending(db, "other")["items"])
        self.assertEqual(call("pending")["items"][0]["review"], review)
        self.assertIn("error", call("publish", review="0" * 64, request_id="b"))
        result = call("publish", review=review, request_id="c")
        self.assertEqual(result["version"], 1)
        self.assertEqual(call("publish", review=review, request_id="c"), result)
        self.assertIn("error", call("publish", review=review, request_id="d"))
        self.assertFalse(call("pending")["items"])
        self.assertEqual(call("list")["items"][0]["name"], "sample")
        filtered = call(
            "read",
            name="sample",
            filters=[dict(column="samples", op="gt", value=52)],
            columns=["target"],
        )
        self.assertEqual(filtered["rows"], [{"target": "item53"}])
        self.assertEqual(call("versions", name="sample")["items"][0]["version"], 1)
        self.assertEqual(
            call("describe", name="sample")["product"]["publisher"], "mastermind"
        )
        for role in ("worker", "analist", "chat", "chat_knowledge"):
            with self.assertRaises(ValueError):
                registry.check(
                    role, "data.publish", {"review": review, "request_id": "x"}
                )

        from unittest.mock import patch
        from psycopg.pq import TransactionStatus

        load = self.p.load

        def withdraw_during_read(connection, campaign, meta):
            self.assertEqual(connection.info.transaction_status, TransactionStatus.IDLE)
            rows = load(connection, campaign, meta)
            self.p.revoke(connection, campaign, meta["name"], meta["receipt"])
            return rows

        with patch.object(self.p, "load", withdraw_during_read):
            self.assertIn("error", call("read", name="sample"))

    def schedule(self, trigger="hourly"):
        import threading
        from contextlib import nullcontext
        from unittest.mock import patch

        from arc_lab.controller import product_jobs as jobs

        self.jobs_mod = jobs
        self.done = threading.Event()
        self.enterContext(patch.dict(os.environ, ARC_SUBSCRIPTION_IMAGE="test-image"))
        self.input_receipt = self.publish(self.output())
        self.db.execute("""UPDATE arc_campaign SET desired='running',run_intent='running',approved=revision,
            blockers='[]', package=repeat('a',40) WHERE name='demo'""")
        spec = {
            "name": "summary",
            "input": "sample",
            "schema_version": 1,
            "columns": [{"name": "count", "type": "integer"}],
            "refresh": trigger,
        }
        with (
            patch.object(
                jobs.repository, "open_repository", return_value=nullcontext(None)
            ),
            patch.object(jobs, "script_at", return_value="print(1)"),
        ):
            review = jobs.register(self.db, "demo", spec)["review"]
            with self.assertRaises(ValueError):
                jobs.register(self.db, "demo", dict(spec, name="changed"), review)
            jobs.register(self.db, "demo", spec, review)
        self.exchange = self.enterContext(patch.object(jobs.peer_relay, "exchange"))
        self.exchange.return_value = {
            "prepared": base64.b64encode(b'[{"count":54}]').decode()
        }

    def test_refresh_lifecycle(self):
        self.schedule()
        db = self.db
        jobs = self.jobs_mod
        job = jobs.claim(db)
        self.assertIsNone(jobs.claim(db))
        jobs.run(db, job, self.done)
        self.assertEqual(jobs.status(db, "demo", "summary")["state"], "published")
        packet = self.exchange.call_args.args[0]
        self.assertEqual(
            set(packet), {"image", "purpose", "campaign", "input", "producer"}
        )
        self.assertEqual(json.loads(packet["input"]), self.rows)
        self.assertEqual(packet["purpose"], "product")
        self.assertIsNone(jobs.claim(db))

        def refresh():
            db.execute("UPDATE arc_product_job SET due=now()")
            jobs.run(db, jobs.claim(db), self.done)
            return jobs.status(db, "demo", "summary")["state"]

        self.assertEqual(refresh(), "unchanged")
        self.exchange.return_value = {
            "prepared": base64.b64encode(b'[{"count":false}]').decode()
        }
        self.assertEqual(refresh(), "invalid output")
        self.assertEqual(
            self.p.dashboard(
                db, {"campaign": "demo", "tool": "data.read", "name": "summary"}
            )["rows"],
            [{"count": 54}],
        )
        self.assertEqual(
            db.execute("SELECT spent FROM arc_campaign WHERE name='demo'").fetchone()[
                "spent"
            ],
            0,
        )
        self.assertEqual(
            db.execute("SELECT count(*) AS n FROM arc_work").fetchone()["n"], 1
        )
        self.p.revoke(db, "demo", "sample", self.input_receipt["receipt"])
        self.assertFalse(self.p.read(db, "demo", "data.list", {})["items"])
        self.assertEqual(refresh(), "input unavailable")
        self.assertEqual(self.exchange.call_count, 3)

    def test_eval_coalescing_and_pause(self):
        from arc_lab.controller import graph

        self.schedule("after_evaluation")
        jobs = self.jobs_mod
        db = self.db
        self.assertIsNone(jobs.claim(db))
        for _ in range(2):
            graph.node(db, "demo", "evaluation", "Test", "", author="evaluator")
        job = jobs.claim(db)
        self.assertIsNone(jobs.claim(db))

        def pause(packet, allowed):
            self.assertTrue(allowed())
            db.execute(
                "UPDATE arc_campaign SET desired='paused',intent_epoch=intent_epoch+1 WHERE name='demo'"
            )
            self.assertFalse(allowed())
            return {"prepared": base64.b64encode(b'[{"count":54}]').decode()}

        self.exchange.side_effect = pause
        jobs.run(db, job, self.done)
        self.assertEqual(
            jobs.status(db, "demo", "summary")["state"], "approval or input changed"
        )
        self.assertIsNone(jobs.latest(db, "demo", "summary"))
        db.execute("UPDATE arc_product_job SET due=now()")
        db.execute("UPDATE arc_campaign SET desired='running' WHERE name='demo'")
        self.assertIsNone(jobs.claim(db))
        graph.node(db, "demo", "evaluation", "Test", "", author="evaluator")
        db.execute("UPDATE arc_campaign SET run_intent='paused'")
        self.assertIsNone(jobs.claim(db))

    def test_external_snapshot(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        from arc_lab.controller import product_snapshots as snapshots
        from arc_lab.controller.storage import digest, encode

        raw = b"".join(encode(dict(i=i, hidden="x" * 300)) + b"\n" for i in range(5000))
        sha = digest(raw)
        spec = dict(
            name="sample",
            schema_version=1,
            expected_latest=0,
            columns=[dict(name="i", type="integer")],
            snapshot=sha,
        )
        with TemporaryDirectory() as root, patch.object(snapshots, "ROOT", Path(root)):
            path = Path(root) / (digest(b"demo") + "-" + sha + ".ndjson")
            path.write_bytes(raw)

            def release(confirm=None):
                return snapshots.publish(self.db, "demo", spec, confirm)

            review = release()["review"]
            receipt = release(review)["receipt"]
            self.assertEqual(release(review)["receipt"], receipt)
            with self.assertRaises(ValueError):
                self.get(campaign="other")
            with self.assertRaises(ValueError):
                self.get(columns="hidden")
            rule = dict(column="i", op="ge", value=4998)
            for bad in (
                dict(rule, column="hidden"),
                dict(rule, value=True),
                dict(rule, value="0"),
                dict(rule, op="sql"),
            ):
                with self.assertRaises(ValueError):
                    self.get(filters=[bad])
            result = self.get(filters=[rule])
            self.assertEqual(result["rows"], [])
            self.assertTrue(result["next_cursor"])
            with self.assertRaises(ValueError):
                self.get(version=1, cursor=result["next_cursor"])
            while result["next_cursor"]:
                result = self.get(
                    filters=[rule], version=1, cursor=result["next_cursor"]
                )
            self.assertEqual(result["rows"], [{"i": 4998}, {"i": 4999}])
            cursor = self.get()["next_cursor"]
            stamp = path.stat().st_mtime_ns
            path.write_bytes(raw.replace(b'"i":0', b'"i":9', 1))
            os.utime(path, ns=(stamp, stamp))
            with self.assertRaisesRegex(ValueError, "checksum"):
                self.get(version=1, cursor=cursor)
            with self.assertRaisesRegex(ValueError, "checksum"):
                release(review)
            path.unlink()
            with self.assertRaisesRegex(ValueError, "unavailable"):
                self.get()
            target = Path(root) / "elsewhere"
            target.write_bytes(raw)
            path.symlink_to(target)
            with self.assertRaises(ValueError):
                self.get()
            path.unlink()
            path.write_bytes(raw)
            os.utime(path, ns=(stamp, stamp))
            self.p.revoke(self.db, "demo", "sample", receipt)
            with self.assertRaises(ValueError):
                self.get(version=1, cursor=cursor)
