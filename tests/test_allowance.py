import os
import sqlite3
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

import test_controller as base


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Allowance(unittest.TestCase):
    connection = base.Controller.connection
    setUp = base.Controller.setUp

    def test_review_requires_exact_frozen_waiver(self):
        from arc_lab.controller import enrollment, legacy, live

        with tempfile.TemporaryDirectory() as root:
            db = sqlite3.connect(Path(root) / "ledger")
            db.execute(
                "CREATE TABLE receipt_waivers(operation text,campaign text,measured_ceiling integer)"
            )
            db.execute("INSERT INTO receipt_waivers VALUES('lost','original',50)")
            db.commit()
            db.close()
            inv = legacy.Inventory(root)
            inv.database("ledger")
            inv.usage.extend(
                [("lost", "worker", None, {}), ("known", "mastermind", 55, {})]
            )
            inv.blockers.append("review needed")
            report = inv.save(
                self.db,
                "demo",
                "owner/demo",
                "a" * 40,
                identity="original",
                budget=100,
                ceiling=50,
                details={},
            )
            valid = dict(
                name="demo",
                revision=1,
                operation="lost",
                spent=55,
                ceiling=75,
                evidence="e" * 64,
                source=report["digest"],
            )

            def grant(**changes):
                return enrollment.allowance(self.db, Namespace(**{**valid, **changes}))

            with patch.object(
                enrollment, "verify", return_value=dict(repository="owner/demo")
            ):
                for change in [
                    dict(ceiling=55),
                    dict(ceiling=101),
                    dict(operation="known"),
                    dict(spent=54),
                    dict(revision=2),
                    dict(source="0" * 64),
                    dict(evidence="invalid"),
                ]:
                    with self.assertRaises(ValueError):
                        grant(**change)
                self.assertEqual(grant()["remaining"], 20)
                with self.assertRaises(ValueError):
                    grant(revision=2)
            c = self.control.campaigns(self.db)[0]
            self.assertEqual(
                (c["spent"], c["unknowns"], c["waived_unknowns"]), (55, 1, 1)
            )
            self.assertEqual(c["blockers"], ["review needed"])
            self.assertEqual(c["desired"], "paused")
            self.assertIsNone(c["approved"])
            inv.verify(
                self.db,
                "demo",
                self.db.execute("SELECT report FROM arc_campaign").fetchone()["report"],
            )
            c["config"] = dict(objective="test", model="demo")
            self.assertFalse(live.ready(dict(c, blockers=[])))
            c["config"]["checks"] = [dict(path="output", test="equals", value="ok")]
            with patch.object(live, "policy", return_value=dict(reserve=10)):
                self.assertTrue(live.ready(dict(c, blockers=[])))
                self.assertFalse(live.ready(dict(c, blockers=[], unknowns=2)))
