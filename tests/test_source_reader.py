import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from arc_lab.controller import dataset


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class DataSource(unittest.TestCase):
    def setUp(self):
        import psycopg

        from arc_lab.controller import agent_env, source_access, source_reader, storage

        self.enterContext(
            patch.dict(
                os.environ,
                ARC_GIT_STACK="owner",
                ARC_ROUTED="1",
                ARC_ENV_KEY_V1="22" * 32,
                ARC_MCP_HOST="demo.test.svc",
            )
        )
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = db = storage.connect()
        self.addCleanup(db.close)
        schema = "test_" + uuid.uuid4().hex
        db.execute("CREATE SCHEMA " + schema)
        self.addCleanup(db.execute, "DROP SCHEMA " + schema + " CASCADE")
        db.execute("SET search_path TO " + schema)
        storage.migrate(db)
        db.execute("""INSERT INTO arc_campaign(name,repository,package,mode,config,budget,ceiling,spent)
            VALUES('demo','demo','test','subscription','{}',100,100,0)""")
        agent_env.command(
            db, {"action": "create", "name": "READER", "value": "fixture-only"}
        )
        source = "prices_" + uuid.uuid4().hex
        thread, request = uuid.uuid4(), uuid.uuid4()
        db.execute(
            """INSERT INTO arc_chat(id,audience,campaign,repository,binding,revision)
            VALUES (%s,'owner','demo','demo','demo','v1')""",
            (thread,),
        )
        from test_campaign_chat import answer

        from arc_lab.controller import chat, chat_runtime

        t = db.execute("SELECT * FROM arc_chat").fetchone()
        row = db.execute("SELECT * FROM arc_campaign").fetchone()
        chat.enqueue(
            db,
            t,
            row,
            {
                "kind": "question",
                "request": str(request),
                "body": "Use READER to connect to data.example.ts.net:5432. PostgreSQL database history, user analyst, "
                f"schema {source}.",
            },
        )
        chat_runtime.claim(db)
        db.execute("UPDATE arc_message SET state='running' WHERE state='starting'")
        receipt = answer("Inspect the available quotes.")
        chat_runtime.deliver(db, request, receipt, None, "")
        chat_runtime.finish(db, request)
        chat_runtime.finish(db, request, receipt)
        self.assertEqual(
            db.execute("SELECT spent FROM arc_campaign").fetchone()["spent"], 3
        )
        self.status = {
            "BackendState": "Running",
            "Peer": {
                "fixture": {
                    "ID": "fixture",
                    "DNSName": "data.example.ts.net.",
                    "InNetworkMap": True,
                    "TailscaleIPs": ["100.85.2.3"],
                }
            },
        }
        self.grant = source_access.bind(db, "demo", request, self.status)
        self.source_reader = source_reader
        db.execute("CREATE SCHEMA " + source)
        self.addCleanup(db.execute, "DROP SCHEMA " + source + " CASCADE")
        self.table = source + ".quotes"
        db.execute("CREATE TABLE " + self.table + "(tick int, price int)")
        db.execute("INSERT INTO " + self.table + " VALUES (2,120),(1,100),(3,110)")

        def connect(destination, credentials):
            self.assertEqual(destination, self.grant.destination)
            self.assertEqual(credentials, {"READER": "fixture-only"})
            return psycopg.connect()

        self.reader = source_reader.PostgreSQL(connect, source)

    def capture(self, selection="quotes", limit=1024):
        return self.source_reader.capture(
            self.db,
            self.grant,
            lambda: self.status,
            self.root,
            self.reader,
            selection,
            limit=limit,
        )

    def test_export(self):
        metadata = self.reader.inspect(
            self.grant.destination, {"READER": "fixture-only"}
        )
        self.assertEqual(metadata["tables"], {"quotes": ["tick", "price"]})
        first = self.capture()
        self.assertNotIn("fixture-only", repr(first))
        self.assertEqual(first, self.capture())
        self.db.execute("INSERT INTO " + self.table + " VALUES (4,90)")
        newer = self.capture()
        self.assertNotEqual(first.snapshot.digest, newer.snapshot.digest)
        store = dataset.Dataset(self.root, "owner", "demo", first.source, limit=1024)
        self.assertEqual(
            store.verified(first.snapshot).read_bytes(),
            b"tick,price\n1,100\n2,120\n3,110\n",
        )
        with self.assertRaises(ValueError):
            self.capture("quotes; DROP TABLE quotes")
        with self.assertRaises(ValueError):
            self.capture(limit=8)

    def test_revoke_during_export(self):
        def stream(*args):
            yield b"input"
            self.status["Peer"].clear()

        with (
            patch.object(self.reader, "export", stream),
            self.assertRaises(PermissionError),
        ):
            self.capture()
        self.assertFalse(any(p.is_file() for p in self.root.rglob("*")))

    def test_https_uses_same_secret_and_snapshot_contract(self):
        from unittest.mock import Mock

        connection = Mock()
        response = connection.getresponse.return_value
        response.status = 200
        response.getheader.side_effect = {"Content-Length": "5"}.get
        response.read.side_effect = [b"12", b"345"]
        self.reader = self.source_reader.HTTPS(lambda endpoint: connection, "READER")
        first = self.capture("/ticks")
        self.assertEqual(first.snapshot.length, 5)
        self.assertNotIn("fixture-only", repr(first))
        connection.request.assert_called_once_with(
            "GET",
            "/ticks",
            headers={
                "Authorization": "Bearer fixture-only",
                "Accept-Encoding": "identity",
            },
        )
        for path in ("https://other.example/", "//other.example/", "/\r\nInjected:1"):
            with self.assertRaises(ValueError):
                self.capture(path)
        response.status = 302
        with self.assertRaises(ValueError):
            self.capture("/redirect")
        self.assertEqual(connection.request.call_count, 2)
        response.status = 200
        response.read.side_effect = [b"12", b""]
        with self.assertRaisesRegex(ValueError, "Truncated"):
            self.capture("/missing")

    def test_queue_to_evaluator_input(self):
        import base64

        from psycopg.types.json import Jsonb

        from arc_lab.controller import (
            data_bridge,
            data_jobs,
            execution,
            tailnet,
        )
        from runner.environment import sources

        db = self.db
        project = Jsonb(dict(id="1", repository="demo", head="a" * 40))
        db.execute("UPDATE arc_chat SET project=%s", (project,))
        db.execute(
            "UPDATE arc_campaign SET github_project=%s,package=%s", (project, "a" * 40)
        )
        db.execute(
            "INSERT INTO " + self.table + " SELECT i,i+110 FROM generate_series(4,20)i"
        )
        self.enterContext(
            patch.dict(
                os.environ, ARC_SUBSCRIPTION_IMAGE="base", ARC_CHECKS_IMAGE="image"
            )
        )

        def call(action, **kwargs):
            return data_bridge.handle(
                db, dict(base="base", stack="owner", action=action, **kwargs)
            )

        target = call("next")
        self.assertEqual(target["host"], "data.example.ts.net")
        job = call("claim", request=target["request"], status=self.status)
        self.assertIsNone(call("claim", request=target["request"], status=self.status))
        with (
            patch.object(tailnet, "host_status", return_value=self.status),
            patch.object(
                sources,
                "postgres",
                side_effect=lambda d, p, plan: self.reader.connect(d, {"READER": p}),
            ),
        ):
            result = sources.export(job)
        result.update(request=job["request"], claim=job["claim"])
        self.assertTrue(call("finish", status=self.status, result=result))
        self.assertFalse(call("finish", status=self.status, result=result))
        c = db.execute("SELECT * FROM arc_campaign").fetchone()
        reply = db.execute("SELECT answer FROM arc_message").fetchone()["answer"]
        self.assertIn("Scoring rules are unchanged", reply)
        self.assertNotIn("fixture-only", reply)
        self.assertEqual(c["desired"], "paused")
        policy = execution.generate(c)
        pin = policy["dataset"]
        self.assertEqual(
            base64.b64encode(data_jobs.read(db, "demo", pin)).decode(),
            result["snapshot"],
        )
        self.assertIsNone(policy["evaluator"])
        with self.assertRaises(ValueError):
            data_jobs.read(db, "other", pin)

    def test_connection_document(self):
        from arc_lab.controller import source_document, data_jobs
        from psycopg.types.json import Jsonb

        db = self.db
        project = Jsonb(dict(id="1", repository="demo", head="a" * 40))
        db.execute(
            "UPDATE arc_campaign SET github_project=%s,package=%s", (project, "a" * 40)
        )
        document = "PGHOST=data.example.ts.net\nPGDATABASE=history\nPGUSER=analyst\nPGPASSWORD=private-sample\nPGTABLE=quotes"
        rid = str(uuid.uuid4())
        with db.transaction():
            result = source_document.submit(
                db, dict(campaign="demo", request=rid, revision=1, document=document)
            )
        self.assertEqual(result["state"], "queued")
        job = data_jobs.claim(db, self.status, rid)
        self.assertEqual(list(job["credentials"].values()), ["private-sample"])
        self.assertTrue(
            data_jobs.finish(
                db, self.status, dict(request=rid, claim=job["claim"], snapshot="YWJj")
            )
        )
        self.assertEqual(source_document.receipt(db, "demo", rid)["state"], "ready")
        self.assertFalse(db.execute("SELECT FROM arc_secret_grant").fetchone())
        for table in ("arc_dataset_job", "arc_message", "arc_audit", "arc_campaign"):
            self.assertNotIn(
                "private-sample", str(db.execute("SELECT * FROM " + table).fetchall())
            )

    def test_cancel_and_rotation(self):
        from arc_lab.controller import chat, data_jobs, live

        db = self.db
        target = self.grant.request
        job = data_jobs.claim(db, self.status, target)
        self.assertEqual(job["credentials"], {"READER": "fixture-only"})
        with patch.object(live, "registration", return_value=True):
            args = dict(campaign="demo", verb="read", tracking=target)
            self.assertEqual(chat.command(db, args)["update"]["state"], "running")
            chat.command(db, dict(campaign="demo", verb="cancel", request=target))
        self.assertFalse(
            data_jobs.finish(
                db,
                self.status,
                dict(request=target, claim=job["claim"], notice="unexpected"),
            )
        )
        self.assertEqual(
            db.execute("SELECT state FROM arc_dataset_job").fetchone()["state"],
            "failed",
        )

    def test_rotation_during_read(self):
        from arc_lab.controller import agent_env, data_jobs

        db = self.db
        job = data_jobs.claim(db, self.status, self.grant.request)
        row = db.execute("SELECT id::text,version FROM arc_secret").fetchone()
        agent_env.command(db, dict(row, action="replace", value="changed"))
        data_jobs.finish(
            db,
            self.status,
            dict(request=job["request"], claim=job["claim"], snapshot="YWJj"),
        )
        self.assertEqual(
            db.execute("SELECT state FROM arc_dataset_job").fetchone()["state"],
            "failed",
        )
        self.assertEqual(
            db.execute("SELECT config FROM arc_campaign").fetchone()["config"], {}
        )

    def test_relay_over_pinned_socket(self):
        import socket

        from arc_lab.controller import tailnet
        from runner.environment import sources

        directory = os.environ["PGHOST"]
        if not directory.startswith("/"):
            self.skipTest("Need a disposable Unix socket")
        with socket.socket(socket.AF_UNIX) as stream:
            stream.connect(directory + "/.s.PGSQL.5432")
            with patch.object(tailnet, "dial", return_value=stream) as dial:
                with sources.postgres(
                    self.grant.destination,
                    "fixture-only",
                    dict(database="postgres", user="postgres"),
                ) as conn:
                    self.assertEqual(conn.execute("SELECT 1").fetchone(), (1,))
                dial.assert_called_once_with(self.grant.destination)


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "controller dependencies required"
)
class SourceInstructions(unittest.TestCase):
    def test_authority(self):
        from arc_lab.controller import data_jobs

        start = "Use READER to connect to data.example.ts.net:5432. "
        pg = "PostgreSQL database history, user analyst, table quotes."
        self.assertIsNone(data_jobs.parse("Example: " + start + pg))
        self.assertEqual(data_jobs.parse(start + pg)["selection"], "quotes")
        for invalid in [
            "Do not import.",
            "Only inspect metadata.",
            "table other.",
            "MySQL.",
        ]:
            with self.subTest(invalid), self.assertRaises(ValueError):
                data_jobs.parse(start + pg + " " + invalid)
        file = "Use READER to read from data.example.ts.net:443. HTTPS path /exports/quotes.csv"
        self.assertEqual(data_jobs.parse(file)["selection"], "/exports/quotes.csv")
        with self.assertRaises(ValueError):
            data_jobs.parse(file.replace("/exports", "/../other"))


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "controller dependencies required"
)
class ConnectionDocument(unittest.TestCase):
    def test_private_fields(self):
        from arc_lab.controller.source_document import decode

        key = "SAMPLE_READER"
        body, plan, value = decode(
            "PGHOST=data.example.ts.net\nPGUSER=analyst\nPGDATABASE=history\nPGTABLE=quotes\nPGPASSWORD=private-sample",
            key,
        )
        self.assertNotIn(value, body + str(plan))
        self.assertEqual(plan["selection"], "quotes")
        _, plan, value = decode(
            "HTTPS_URL=https://data.example.ts.net/files/latest.json\nBEARER_TOKEN=private-sample",
            key,
        )
        self.assertEqual(plan["selection"], "/files/latest.json")
        with self.assertRaises(ValueError):
            decode(
                "HTTPS_URL=https://bad@data.example.ts.net/files/latest.json\nBEARER_TOKEN=private-sample",
                key,
            )
