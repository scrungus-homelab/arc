import os
import sys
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
                "body": "Use READER to connect to data.example.ts.net:5432. Test quotes.",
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
        source = "prices_" + uuid.uuid4().hex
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

    @unittest.skipUnless(sys.platform == "linux", "Linux evaluator isolation")
    def test_offline_replay_after_refresh(self):
        import json
        import subprocess
        import sys

        first = self.capture()
        self.db.execute("INSERT INTO " + self.table + " VALUES (4,90)")
        second = self.capture()
        store = dataset.Dataset(self.root, "owner", "demo", first.source, limit=1024)
        # Synthetic protected score. A strategy chooses its position before the next tick.
        # Score the decisions using the protected prices, ignoring any self-reported result.
        evaluator = """
import csv, hashlib, io, json, os, sys
from arc_lab.controller.checks import isolate
isolate()
assert 'READER' not in os.environ and 'PGHOST' not in os.environ
raw = sys.stdin.buffer.read()
prices = [int(row['price']) for row in csv.DictReader(io.StringIO(raw.decode()))]
def replay(decide):
    return sum(decide(prices[:i]) * (prices[i]-prices[i-1]) for i in range(1,len(prices)))
print(json.dumps(dict(dataset=hashlib.sha256(raw).hexdigest(),
    baseline=replay(lambda history: 0), candidate=replay(lambda history: 1),
    negative=replay(lambda history: -1))))
"""

        def compare(export):
            return json.loads(
                subprocess.check_output(
                    [sys.executable, "-B", "-c", evaluator],
                    input=store.verified(export.snapshot).read_bytes(),
                    env={},
                )
            )

        result = compare(first)
        self.assertEqual(
            result,
            {
                "dataset": first.snapshot.digest,
                "baseline": 0,
                "candidate": 10,
                "negative": -10,
            },
        )
        self.assertEqual(compare(second)["candidate"], -10)
        self.assertEqual(compare(first), result)
