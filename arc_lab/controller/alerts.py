"""Local outbox for the trusted host bridge. No tenant-controlled addresses or text."""

import argparse
import json
import os
import re
import uuid

from . import incidents, storage


def check(stack, recipient):
    if not (
        incidents.enabled()
        and os.getenv("ARC_ALERT_PULL") in (recipient, "both")
        and re.fullmatch(r"u[a-f0-9]{19}", stack)
        and stack == os.getenv("ARC_GIT_STACK")
        and recipient in ("admin", "owner")
    ):
        raise PermissionError("No trusted delivery route")


def claim(db, stack, recipient):
    check(stack, recipient)
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(12401657)")
        # After transport loss the trusted relay reuses this exact batch as
        # its inbox key. Never create a new delivery for an ambiguous attempt.
        retry = db.execute(
            """SELECT batch FROM arc_alert WHERE recipient=%s AND
            status='claimed' AND due<=now() ORDER BY due LIMIT 1""",
            (recipient,),
        ).fetchone()
        if retry:
            rows = db.execute(
                """SELECT i.id,i.cause,i.operation,a.transition FROM arc_alert a
                JOIN arc_incident i ON i.id=a.incident WHERE a.batch=%s AND a.recipient=%s
                AND a.status='claimed' ORDER BY i.id FOR UPDATE OF a""",
                (retry["batch"], recipient),
            ).fetchall()
        else:
            rows = db.execute(
                """SELECT i.id,i.cause,i.operation,a.transition FROM arc_alert a
          JOIN arc_incident i ON i.id=a.incident
          WHERE a.status='pending' AND a.recipient=%s AND a.due<=now()
          AND (a.transition='cleared' OR i.resolved IS NULL)
          ORDER BY a.due,i.id LIMIT 32 FOR UPDATE OF a SKIP LOCKED""",
                (recipient,),
            ).fetchall()
        if not rows:
            return None
        first = rows[0]
        transition, cause = first["transition"], first["cause"]
        group = [
            r
            for r in rows
            if r["transition"] == transition
            and r["cause"] == cause
            and (r == first or cause in incidents.SHARED)
        ]
        batch = retry["batch"] if retry else uuid.uuid4()
        ids = [r["id"] for r in group]
        db.execute(
            """UPDATE arc_alert SET batch=%s,status='claimed',attempts=attempts+1,due=now()+interval '5 minutes'
            WHERE incident=ANY(%s) AND transition=%s AND recipient=%s""",
            (batch, ids, transition, recipient),
        )
        message = (
            "Issue cleared." if transition == "cleared" else incidents.CAUSES[cause][1]
        )
        return dict(
            batch=str(batch),
            incidents=ids,
            transition=transition,
            cause=cause,
            message=message,
            url="https://arc.lab/",
            operations=[
                str(r["operation"])
                for r in group
                if r["operation"] and recipient == "admin"
            ],
        )


def acknowledge(db, stack, recipient, batch, accepted):
    """Only a known rejection may receive a new delivery key."""
    check(stack, recipient)
    with db.transaction():
        rows = db.execute(
            """SELECT a.incident,a.transition,a.attempts,i.resolved FROM arc_incident i
            JOIN arc_alert a ON a.incident=i.id WHERE batch=%s AND recipient=%s AND status='claimed'
            ORDER BY i.id FOR UPDATE OF i,a""",
            (uuid.UUID(batch), recipient),
        ).fetchall()
        if not rows:
            raise ValueError("No matching claim")
        for r in rows:
            resolved = r["resolved"] and r["transition"] == "attention"
            status = "queued" if accepted else "cancelled" if resolved else "pending"
            db.execute(
                """UPDATE arc_alert SET status=%s,due=now()+make_interval(secs=>%s)
                WHERE batch=%s AND incident=%s""",
                (
                    status,
                    incidents.delay(r["attempts"] - 1),
                    uuid.UUID(batch),
                    r["incident"],
                ),
            )
            if accepted and resolved:
                incidents.enqueue(db, r["incident"], "cleared")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stack")
    parser.add_argument("recipient", choices=("owner", "admin"))
    parser.add_argument("action", choices=("claim", "accepted", "rejected"))
    parser.add_argument("batch", nargs="?")
    args = parser.parse_args()
    check(args.stack, args.recipient)
    with storage.connect() as db:
        if args.action == "claim":
            print(json.dumps(claim(db, args.stack, args.recipient)))
        elif args.batch:
            acknowledge(
                db, args.stack, args.recipient, args.batch, args.action == "accepted"
            )
        else:
            parser.error("batch required")


if __name__ == "__main__":
    main()
