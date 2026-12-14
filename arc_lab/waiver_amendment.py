"""One operation-specific extension to an exhausted historic waiver."""
import hashlib
import json
import re
import time
from uuid import UUID
from .receipt_waiver import exists, blocks

TABLE = "waiver_repair_amendments"


def binding(spec):
    repair = (spec or {}).get("repair")
    if repair:
        return repair["original_worker"], hashlib.sha256(json.dumps(repair, sort_keys=True).encode()).hexdigest()


def grant(db, pair):
    if pair and exists(db, TABLE):
        return db.execute("""SELECT repair_operation, ceiling FROM waiver_repair_amendments
            WHERE parent=? AND binding=?""", pair).fetchone()


def ceiling(db, spec, ordinary):
    row = grant(db, binding(spec))
    return row[1] if row else ordinary


def prepare(db, campaign, waived, approval, operation, parent, pin, amount, reason, expect=None):
    from .token_usage import summary
    for identity in (campaign, waived, approval, operation, parent):
        if str(UUID(identity)) != identity:
            raise ValueError("canonical UUID required")
    if not re.fullmatch("[a-f0-9]{64}", pin) or not reason.strip() or len(reason)>500 or not 0 < amount < 2**63:
        raise ValueError("invalid amendment terms")
    terms = json.dumps([campaign,waived,approval,operation,parent,pin,amount,reason])
    with db:
        db.execute("BEGIN IMMEDIATE" if expect is not None else "BEGIN")
        if exists(db, TABLE):
            prior = db.execute("SELECT terms,preview,ceiling FROM waiver_repair_amendments WHERE approval=?", (approval,)).fetchone()
            if prior:
                if prior[:2] != (terms,expect):
                    raise ValueError("approval already issued with different terms or preview")
                return dict(status="already applied", preview=expect, ceiling=prior[2])
            if db.execute("SELECT 1 FROM waiver_repair_amendments WHERE waived=? OR repair_operation=? OR parent=?", (waived,operation,parent)).fetchone():
                raise ValueError("waiver or repair already amended")
        scope=db.execute("SELECT campaign_id,token_limit FROM campaign_scope WHERE singleton=1").fetchone()
        if not scope or scope[0]!=campaign or not exists(db,"receipt_waivers"):
            raise ValueError("campaign or historical waiver missing")
        rows=db.execute("SELECT operation,measured_ceiling FROM receipt_waivers WHERE campaign=?", (campaign,)).fetchall()
        if len(rows)!=1 or rows[0][0]!=waived:
            raise ValueError("requires a single matching historical waiver")
        previous=rows[0][1]
        limit=previous+amount
        state=summary(db)
        if blocks(state) or not previous <= state["known_tokens"] < limit or limit>int(scope[1]):
            raise ValueError("unresolved, exhausted or over-cap amendment")
        if (not exists(db,"codex_roles") or not db.execute("""SELECT 1 FROM codex_attempts JOIN codex_roles USING(operation)
                 WHERE operation=? AND role='worker' AND input_total IS NOT NULL""",(parent,)).fetchone()
            or db.execute("SELECT 1 FROM codex_attempts WHERE operation=?",(operation,)).fetchone()
            or exists(db,"repair_admissions") and db.execute("SELECT 1 FROM repair_admissions WHERE parent=?",(parent,)).fetchone()):
            raise ValueError("expected a settled worker and a fresh repair")
        for table, condition in (("limit_tasks","finished=0"),("async_runs","result IS NULL"),("catalog_handoffs","phase='claimed'")):
            if exists(db,table) and db.execute(f"SELECT 1 FROM {table} WHERE {condition} LIMIT 1").fetchone():
                raise ValueError("campaign is not idle")
        snapshot=hashlib.sha256(terms.encode())
        for line in db.iterdump():
            snapshot.update(b"\0"+line.encode())
        preview=snapshot.hexdigest()
        if expect is not None:
            if expect!=preview:
                raise ValueError("stale or mismatched preview")
            db.execute("""CREATE TABLE IF NOT EXISTS waiver_repair_amendments(
                approval TEXT PRIMARY KEY, waived TEXT UNIQUE NOT NULL, repair_operation TEXT UNIQUE NOT NULL,
                parent TEXT UNIQUE NOT NULL, binding TEXT NOT NULL, terms TEXT NOT NULL, preview TEXT NOT NULL,
                prior_ceiling INTEGER NOT NULL, ceiling INTEGER NOT NULL, recorded_ns INTEGER NOT NULL)""")
            db.execute("INSERT INTO waiver_repair_amendments VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (approval,waived,operation,parent,pin,terms,preview,previous,limit,time.time_ns()))
        return dict(status="preview" if expect is None else "applied", preview=preview, prior_ceiling=previous,
                    ceiling=limit, known_tokens=state["known_tokens"], repair_operation=operation)
