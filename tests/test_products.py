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
                    query = "read&name=sample&version=1&columns=target"
                    self.assertEqual(get(query)[1]["rows"][0], {"target": "item0"})
                    self.assertEqual(get("publish&name=sample")[0], 400)
                    cli("--revoke", receipt)
                    self.assertEqual(get(query)[0], 400)
                finally:
                    http.shutdown()
                    thread.join()
