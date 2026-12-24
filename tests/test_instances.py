"""Two independent databases in a disposable local PostgreSQL installation."""
import os
import unittest
import uuid
from unittest.mock import patch

import test_controller as base


class Instances(unittest.TestCase):
    @patch.dict(os.environ, ARC_INFERENCE_NAMESPACE="arc-demo-inference",
                ARC_EVALUATION_NAMESPACE="arc-demo-evaluation")
    def test_destinations(self):
        from arc_lab.controller import live, resources

        runtime = live.Live(None)
        self.assertEqual(runtime.agent.namespace, "arc-demo-inference")
        self.assertEqual(runtime.evaluator.namespace, "arc-demo-evaluation")
        with patch.object(resources, "read_quota", side_effect=ValueError) as read:
            with self.assertRaises(ValueError):
                resources.check_quota(resources.DEFAULT)
            read.assert_called_once_with(runtime.evaluator.namespace, "evaluation")

    @unittest.skipUnless(os.getenv("ARC_TEST_DATABASES") == "1", "requires temporary createdb")
    def test_same_name_restart_rollback(self):
        import psycopg
        from psycopg.rows import dict_row
        from arc_lab.controller import control, storage

        root = storage.connect()
        self.addCleanup(root.close)
        self.assertTrue(root.info.host.startswith("/"))
        names = ["test_arc_" + uuid.uuid4().hex for _ in range(2)]
        jobs = [base.Jobs(), base.Jobs()]

        def instance(i, release):
            db = psycopg.connect(dbname=names[i], autocommit=True, row_factory=dict_row)
            self.addCleanup(db.close)
            storage.migrate(db)
            return db, control.Coordinator(db, release, jobs[i])

        def change(db, action, **args):
            control.change(db, dict(name="same", reason="test", action=action,
                request=str(uuid.uuid4()), **args), "test", True)

        active = []
        for i, name in enumerate(names):
            root.execute("CREATE DATABASE " + name)
            self.addCleanup(root.execute, "DROP DATABASE " + name)
            db, scheduler = instance(i, "base")
            change(db, "create", repository="owner/same", mode="fixture", model="fixture",
                   objective="test", budget=10+i, turns=2)
            change(db, "approve", revision=1)
            jobs[i].outcome = "finished"
            scheduler.reconcile(scheduler.reserve())
            active.append((db, scheduler))
        admin, personal = active
        with self.assertRaises(RuntimeError):
            instance(1, "premature")
        personal[0].close()
        db, updated = instance(1, "personal")
        updated.reconcile(updated.reserve())
        db.close()
        restored, _ = instance(1, "base")
        for i, db in enumerate([admin[0], restored]):
            row = control.campaigns(db)[0]
            self.assertEqual((row["budget"], row["spent"]), (10+i, 1+i))
        admin[1].reconcile(admin[1].reserve())
        self.assertEqual([j["framework"] for j in jobs[0].sent], ["base", "base"])
        self.assertEqual([j["framework"] for j in jobs[1].sent], ["base", "personal"])
