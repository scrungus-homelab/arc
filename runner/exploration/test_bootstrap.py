"""Integration checks use a new database on a disposable local PostgreSQL server."""

import os
import unittest
import uuid
from unittest.mock import patch

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from . import bootstrap as demo


class Guards(unittest.TestCase):
    def test_wrong_environment(self):
        for key in (*demo.STAGING, "PGHOSTADDR", "PGOPTIONS", "ARC_SUBSCRIPTION_IMAGE"):
            with self.subTest(key=key), patch.dict(
                os.environ, demo.STAGING, clear=True
            ):
                os.environ[key] = "unexpected"
                with self.assertRaises(RuntimeError):
                    demo.check_environment()


@unittest.skipUnless(
    os.getenv("ARC_DEMO_TEST_SOCKET", "").startswith("/"),
    "local disposable socket required",
)
class Startup(unittest.TestCase):
    def setUp(self):
        self.options = dict(
            host=os.environ["ARC_DEMO_TEST_SOCKET"],
            autocommit=True,
            row_factory=dict_row,
        )
        admin = psycopg.connect(dbname="postgres", **self.options)
        self.addCleanup(admin.close)
        self.name = "synthetic_test_" + uuid.uuid4().hex
        identifier = sql.Identifier(self.name)
        admin.execute(sql.SQL("CREATE DATABASE {}").format(identifier))
        self.addCleanup(admin.execute, sql.SQL("DROP DATABASE {}").format(identifier))

    def connect(self):
        return psycopg.connect(dbname=self.name, **self.options)

    def test_conflicts(self):
        with self.connect() as db, self.connect() as leader:
            leader.execute("SELECT pg_advisory_lock(%s)", (demo.control.LEADER,))
            with self.assertRaisesRegex(RuntimeError, "active"):
                demo.bootstrap(db)
            leader.close()
            db.execute("CREATE TABLE unrelated (id int)")
            with self.assertRaisesRegex(RuntimeError, "fresh"):
                demo.bootstrap(db)
            self.assertIsNone(
                db.execute("SELECT to_regclass('arc_version') AS v").fetchone()["v"]
            )

    def test_retry(self):
        # Disconnect after the first worker, while its grade is in flight.
        observe = demo.OfflineJobs.observe

        def disconnect(runtime, body, uid):
            result = observe(runtime, body, uid)
            if runtime.pending:
                db.close()
                raise ConnectionError("simulated init exit")
            return result

        with self.connect() as db, patch.object(
            demo.OfflineJobs, "observe", disconnect
        ):
            with self.assertRaises(psycopg.Error):
                demo.bootstrap(db)
        with self.connect() as db:
            self.assertIsNone(
                db.execute("SELECT to_regclass('arc_version') AS v").fetchone()["v"]
            )
            self.assertEqual(demo.bootstrap(db), "completed")
            before = demo.graph.view(db, demo.NAME)
            generation = db.execute("SELECT generation FROM arc_version").fetchone()
        with self.connect() as db:
            self.assertEqual(demo.bootstrap(db), "already complete")
            self.assertEqual(before, demo.graph.view(db, demo.NAME))
            self.assertEqual(
                generation, db.execute("SELECT generation FROM arc_version").fetchone()
            )
            self.assertEqual(
                db.execute("SELECT count(*) AS n FROM arc_usage").fetchone()["n"], 6
            )
