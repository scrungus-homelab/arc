"""Observe verified directory intent without cluster, Git or router write access."""
import http.client
import json
import os
from pathlib import Path
import signal
import sqlite3
import ssl
import threading
import time

from .planner import Account, Binding
from .registry import reconcile


def decode(payload, now):
    doc = json.loads(payload)
    if (set(doc) != {"issued","complete","version","accounts"}
            or doc["complete"] is not True or type(doc["version"]) is not int
            or doc["version"] != 2 or type(doc["issued"]) is not int
            or not 0 <= now-doc["issued"] <= 60 or not isinstance(doc["accounts"], list)):
        raise ValueError("invalid directory snapshot")
    records = []
    for row in doc["accounts"]:
        if set(row) != {"uid","entitled","profile","suspended","admin","github"}:
            raise ValueError("unexpected identity fields")
        if row["github"] is not None and (type(row["github"]) is not int or row["github"] <= 0):
            raise ValueError("invalid GitHub identity")
        records.append(Account(**row))
    return records


def fetch(host, port, tls):
    ctx = ssl.create_default_context(cafile=tls/"ca.crt")
    ctx.load_cert_chain(tls/"client.crt", tls/"client.key")
    conn = http.client.HTTPSConnection(host, port, context=ctx, timeout=15)
    try:
        conn.request("GET", "/v2/arc")
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("inventory unavailable")
        payload = response.read(1048577)
        if len(payload) > 1048576:
            raise ValueError("oversize inventory")
        return decode(payload, int(time.time()))
    finally:
        conn.close()


def poll(db, tls, writer=None):
    owner = Binding(**json.loads((tls/"owner.json").read_text()))
    accounts = fetch(os.environ["INVENTORY_HOST"], 9444, tls)
    if [a.uid for a in accounts if a.admin and a.entitled and not a.suspended] != [owner.uid]:
        raise ValueError("owner drift")
    # Management only accepts directory identities. Branch access is independent.
    result = reconcile(db, owner, accounts, [], revision=time.time_ns(), complete=True)
    if writer is not None:
        return writer.sync(db, result, {a.uid for a in accounts if a.profile and a.entitled and not a.suspended and not a.admin})
    return {"accounts":len(accounts), "reservations":len(result.bindings),
            "planned":len(result.steps), "blocked":len(result.blocked)}


def main():
    # PID 1 must handle TERM. Finish any reconciliation already in progress.
    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    os.umask(0o077)
    db = sqlite3.connect("/state/registry.db")
    writer = None
    if os.environ.get("ARC_WRITE_STACKS") == "1":
        from .writer import Writer
        writer = Writer.start()
    last = None
    while not stopping.is_set():
        try:
            summary = poll(db, Path("/config"), writer)
            Path("/state/success").touch()
        except Exception as exc:
            summary = {"unavailable":type(exc).__name__}
        if summary != last:
            print(json.dumps(summary), flush=True)
            last = summary
        stopping.wait(30)
    db.close()


if __name__ == "__main__":
    main()
