"""Create personal source refs only for fresh, routed and verified profiles."""
import json
import os
from pathlib import Path
import sqlite3
import time
import threading

from .github import Repository
from .planner import Binding
from .publication import create_personal_ref, sign
from .discovery import refresh


def eligible(doc, now):
    if not 0 <= now - doc["Issued"] < 90:
        return {}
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
        with db:
            # Only the stack owns the permanent ref. An ID explicitly linked
            # to a different account later cannot inherit a previous stack.
            db.execute("UPDATE source_refs SET github=NULL WHERE github=? AND stack!=?",
                       (binding.github,binding.stack))
            reserved = db.execute("INSERT OR IGNORE INTO source_refs VALUES(?,?,?,?)",
                                  (binding.stack, binding.github, "pending", create.revision))
        if not reserved.rowcount:
            continue
        try:
            create(binding, lambda: load().get(uid))
            state = "created"
        except Exception as exc:
            # A lost response can mean GitHub already created the ref. Never adopt it.
            print("Personal branch requires review", type(exc).__name__, flush=True)
            state = "review"
        with db:
            db.execute("UPDATE source_refs SET status=? WHERE stack=?", (state, binding.stack))


class Creator:
    def __init__(self, config):
        self.app = config["id"]
        self.source = Repository(**config["source"])
        self.revision = config["release"]

    def __call__(self, binding, current):
        jwt = sign(self.app, Path("/signer/key.pem").read_bytes())
        return create_personal_ref(self.app, jwt, self.source, binding,
                                   self.revision, current)


def main():
    os.umask(0o077)
    db = sqlite3.connect("/state/links.db")
    create = Creator(json.loads(Path("/signer/source.json").read_text()))

    def load():
        return eligible(json.loads(Path("/fleet/source.json").read_text()), int(time.time()))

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
    start_reads(create.app)
    while True:
        try:
            reconcile(db, load, create)
            update()
        except Exception as exc:
            print("Source inventory unavailable", type(exc).__name__, flush=True)
        time.sleep(30)


if __name__ == "__main__":
    main()
