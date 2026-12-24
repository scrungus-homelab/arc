"""Operator-only local registry. One serial transaction per complete snapshot."""
from dataclasses import asdict
import json
import sqlite3

from .planner import Binding, plan


def reconcile(db: sqlite3.Connection, owner, accounts, observed, *, revision,
              complete, source_enabled=False):
    if type(revision) is not int or revision <= 0:
        raise ValueError("expected monotonic inventory revision")
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS registry(
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            owner TEXT NOT NULL, revision INTEGER NOT NULL, records TEXT NOT NULL)""")
        row = db.execute("SELECT owner,revision,records FROM registry").fetchone()
        pin = json.dumps(asdict(owner), sort_keys=True)
        if row and (pin != row[0] or revision <= row[1]):
            raise ValueError("owner drift or stale inventory")
        records = [Binding(**v) for v in json.loads(row[2])] if row else []
        result = plan(owner, accounts, records, observed, complete=complete,
                      source_enabled=source_enabled)
        if complete is True:
            db.execute("INSERT OR REPLACE INTO registry VALUES(1,?,?,?)",
                       (pin, revision, json.dumps([asdict(b) for b in result.bindings])))
        return result
