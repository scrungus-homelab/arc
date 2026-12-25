import os
import unittest
from uuid import uuid4


@unittest.skipUnless(os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required")
class Generations(unittest.TestCase):
    def setUp(self):
        from arc_lab.controller import storage, environments
        self.env = environments
        self.db = db = storage.connect()
        self.addCleanup(db.close)
        schema = "test_" + uuid4().hex
        db.execute("CREATE SCHEMA " + schema)
        self.addCleanup(db.execute, "DROP SCHEMA " + schema + " CASCADE")
        db.execute("SET search_path TO " + schema)
        storage.migrate(db)
        storage.migrate(db)
        for name in ("first", "second"):
            db.execute("""INSERT INTO arc_campaign(name,repository,package,mode,desired,activity,config,budget,spent)
                          VALUES (%s,%s,'','subscription','paused','paused','{}',100,0)""", (name, 'demo/'+name))

    def ready(self, epoch, recipe):
        e = self.env
        build = e.request(self.db, "first", uuid4(), epoch, recipe)
        for stage in ("requested", "resolving", "building"):
            e.advance(self.db, "first", build, stage)
        with self.assertRaises(ValueError):
            e.advance(self.db, "first", build, "verifying", evidence=dict(
                recipe="0"*64, userspace="d"*64, proof="e"*64))
        e.advance(self.db, "first", build, "verifying", evidence=dict(
            recipe=recipe, userspace="d"*64, proof="e"*64))
        return build

    def test_dedup_and_retry(self):
        e, db = self.env, self.db
        key = uuid4()
        build = e.request(db, "first", key, 0, "a"*64)
        self.assertEqual(build, e.request(db, "first", uuid4(), 0, "a"*64))
        with self.assertRaises(ValueError):
            e.request(db, "first", key, 0, "b"*64)
        with self.assertRaises(ValueError):
            e.activate(db, "first", 0, build)
        e.advance(db, "first", build, "requested", failure="timeout")
        self.assertEqual(build, e.request(db, "first", key, 0, "a"*64))
        self.assertNotEqual(build, e.request(db, "first", uuid4(), 0, "a"*64))
        with self.assertRaises(ValueError):
            e.advance(db, "first", build, "requested")
        self.assertEqual(e.active(db, "first")["epoch"], 0)

    def test_conflict_and_rollback(self):
        e, db = self.env, self.db
        one = self.ready(0, "a"*64)
        competing = self.ready(0, "b"*64)
        with self.assertRaises(ValueError):
            e.activate(db, "second", 0, one)
        self.assertEqual(e.activate(db, "first", 0, one)["epoch"], 1)
        for epoch, rollback in ((0, False), (1, False), (1, True)):
            with self.assertRaises(ValueError):
                e.activate(db, "first", epoch, competing, rollback=rollback)
        two = self.ready(1, "c"*64)
        self.assertEqual(e.activate(db, "first", 1, two)["epoch"], 2)
        self.assertEqual(e.activate(db, "first", 2, one, rollback=True)["epoch"], 3)
        self.assertEqual(e.active(db, "first")["build"], one)
        self.assertIsNone(e.active(db, "second")["build"])
        self.assertEqual(db.execute("SELECT count(*) AS n FROM arc_campaign WHERE desired='paused' AND budget=100 AND spent=0").fetchone()["n"], 2)
