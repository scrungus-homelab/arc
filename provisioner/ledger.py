"""Operator-only review of accepted personal changes. No HTTP listener."""
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from uuid import UUID

from .branches import eligible
from .github import Repository
from .publication import Approval, publish_personal, sign


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def match(grants, bindings, stack, intent):
    # This file is mounted only by the trusted operator chart. Fail closed on
    # conflicting reservations, including the existing deploy-key writers.
    names = {name.lower() for name in grants["reserved"]}
    ids = set()
    campaigns = set()
    selected = None
    for product in grants["products"]:
        target = Repository(**product["target"])
        key = product["stack"], product["campaign"]
        if target.full_name.lower() in names or target.repository in ids or key in campaigns:
            raise PermissionError("conflicting product reservation")
        names.add(target.full_name.lower())
        ids.add(target.repository)
        campaigns.add(key)
        if key == (stack, intent["campaign"]):
            selected = product, target
    if not selected:
        raise PermissionError("no approved product")
    product, target = selected
    users = [b for b in bindings.values() if b.stack == stack and b.active]
    if (len(users) != 1 or users[0].github != target.owner
            or users[0].subject != users[0].uid
            or target.full_name.lower() != intent["repository"].lower()
            or not re.fullmatch("[0-9a-f]{64}",product["policy"])
            or product["policy"] != intent["policy"]
            or type(intent["integrate"]) is not bool or not product["paths"]
            or not isinstance(product["paths"],list)
            or str(UUID(intent["operation"])) != intent["operation"]):
        raise PermissionError("grant or policy changed")
    return Approval(users[0].uid,target,intent["campaign"],intent["operation"],
                    intent["stamp"],tuple(product["paths"]),intent["base"],intent["commit"],
                    intent["main"],intent["integrate"])


def publish(db, load, stack, intent, confirmed, execute):
    def current():
        return match(*load(),stack,intent)
    approval = current()
    packet = {"stack":stack, "request":intent, "target":vars(approval.target),
              "paths":list(approval.paths), "uid":approval.uid}
    fingerprint = digest(packet)
    if confirmed is None:
        return dict(review=fingerprint, **packet)
    if confirmed != fingerprint:
        raise PermissionError("review changed")
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS publications(
            repository INTEGER, operation TEXT, fingerprint TEXT UNIQUE,
            state TEXT, reviewed INTEGER, PRIMARY KEY(repository,operation))""")
        db.execute("INSERT OR IGNORE INTO publications VALUES(?,?,?,'pending',?)",
                   (approval.target.repository,approval.operation,fingerprint,int(time.time())))
        row = db.execute("SELECT fingerprint,state FROM publications WHERE repository=? AND operation=?",
                         (approval.target.repository,approval.operation)).fetchone()
        if row[0] != fingerprint:
            raise PermissionError("review differs from recorded intent")
        if row[1] == "published":
            return dict(commit=approval.commit, replay=True)
    # Pending survives failures. An exact retry verifies the expected remote tip.
    commit = execute(approval,intent["changes"],current)
    if commit != approval.commit:
        raise ValueError("unconfirmed publication")
    with db:
        db.execute("UPDATE publications SET state='published' WHERE fingerprint=?", (fingerprint,))
    return dict(commit=commit)


def load():
    return (json.loads(Path("/products/grants.json").read_text()),
            eligible(json.loads(Path("/fleet/source.json").read_text()), int(time.time())))


def main():
    stack, *confirmation = sys.argv[1:]
    if len(confirmation)>1 or not re.fullmatch("u[0-9a-f]{19}", stack):
        raise ValueError("invalid selection")
    raw=sys.stdin.buffer.read((10<<20)+1)
    if len(raw)>10<<20:
        raise ValueError("oversized request")
    def execute(approval, changes, current):
        app = json.loads(Path("/signer/source.json").read_text())["id"]
        return publish_personal(app,sign(app,Path("/signer/key.pem").read_bytes()),
                                approval,changes,current)
    with sqlite3.connect("/state/links.db") as db:
        print(json.dumps(publish(db,load,stack,json.loads(raw),
                                 confirmation[0] if confirmation else None,execute),indent=2))


if __name__ == "__main__":
    main()
