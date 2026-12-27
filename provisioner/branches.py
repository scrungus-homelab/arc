"""Create personal source refs only for fresh, routed and verified profiles."""
import json
import os
from pathlib import Path
import signal
import sqlite3
import time
import threading

from .github import Repository
from .planner import Binding
from .publication import create_personal_ref, sign
from .discovery import refresh, StaleRoutes


def eligible(doc, now):
    try:
        return fresh_bindings(doc, now)
    except StaleRoutes:
        # Authorization consumers deny stale grants. The inventory writer
        # propagates StaleRoutes so that it never publishes a false deletion.
        return {}


def fresh_bindings(doc, now):
    if not 0 <= now - doc["Issued"] < 90:
        raise StaleRoutes()
    result = {}
    for route in doc["Routes"]:
        if route.get("Source") is not True or route["Ready"] is not True:
            continue
        uid = route["Subject"]
        github = route.get("GitHub")
        if type(github) is not int or github <= 0:
            continue
        if (uid in result or route["ID"] in {r.stack for r in result.values()}
                or github in {r.github for r in result.values()}):
            raise ValueError("ambiguous binding")
        result[uid] = Binding(uid, route["ID"], uid, github, True)
    return result


def reconcile(db, load, create):
    db.execute("""CREATE TABLE IF NOT EXISTS source_refs(
              stack TEXT PRIMARY KEY, github INTEGER UNIQUE, status TEXT, revision TEXT)""")
    for uid, binding in load().items():
        if db.execute("SELECT 1 FROM source_refs WHERE stack=?", (binding.stack,)).fetchone():
            continue

        claimed = False

        def reserve(revision):
            nonlocal claimed
            # Persist intent only after a successful read. A failed lookup is safe
            # to retry, but a lost ref creation response needs inspection.
            with db:
                db.execute("UPDATE source_refs SET github=NULL WHERE github=? AND stack!=?",
                           (binding.github, binding.stack))
                row = db.execute("INSERT OR IGNORE INTO source_refs VALUES(?,?,?,?)",
                                 (binding.stack, binding.github, "pending", revision))
            claimed = row.rowcount == 1
            return claimed

        try:
            create(binding, lambda: load().get(uid), reserve)
            state = "created"
        except Exception as exc:
            state = "review"
            action = "requires review" if claimed else "lookup will retry"
            print("Personal branch", action, type(exc).__name__, flush=True)
        if not claimed:
            continue
        with db:
            db.execute("UPDATE source_refs SET status=? WHERE stack=? AND status='pending'",
                       (state, binding.stack))


class Creator:
    def __init__(self, config):
        self.app = config["id"]
        self.source = Repository(**config["source"])

    def __call__(self, binding, current, reserve):
        jwt = sign(self.app, Path("/signer/key.pem").read_bytes())
        return create_personal_ref(self.app, jwt, self.source, binding,
                                   current, reserve)


def main():
    # PID 1 must handle TERM. Finish any reconciliation already in progress.
    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    os.umask(0o077)
    db = sqlite3.connect("/state/links.db")
    create = Creator(json.loads(Path("/signer/source.json").read_text()))

    def load():
        return fresh_bindings(json.loads(Path("/fleet/source.json").read_text()), int(time.time()))

    from .checkout import start
    lock = threading.Lock()
    last = 0
    def update(subject=None, stack=None):
        nonlocal last
        with lock:
            bindings = load()
            if subject is not None:
                if subject not in bindings:
                    return True
                if bindings[subject].stack != stack:
                    return False
                if time.monotonic() - last < 3:
                    return True
            jwt = sign(create.app, Path("/signer/key.pem").read_bytes()) if bindings else None
            refresh(Path("/inventory"), bindings, create.app, jwt, load)
            last = time.monotonic()
            return True
    start(Path("/inventory"), load, create.app, update)
    from .git_reads import start as start_reads
    start_reads(create.app, update)
    while not stopping.is_set():
        try:
            reconcile(db, load, create)
            update()
        except StaleRoutes:
            # Never publish an empty inventory from expired routes. All access
            # still requires both current projections at the point of use.
            stopping.wait(1)
            continue
        except Exception as exc:
            print("Source inventory unavailable", type(exc).__name__, flush=True)
        stopping.wait(30)
    db.close()


if __name__ == "__main__":
    main()
