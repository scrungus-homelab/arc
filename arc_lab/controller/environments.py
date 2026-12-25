"""Campaign-scoped environment generations. No build commands or network access."""

import re
from uuid import uuid4

from psycopg.types.json import Jsonb


NEXT = {"requested": "resolving", "resolving": "building", "building": "verifying", "verifying": "ready"}
FAILURES = {"fetch", "timeout", "integrity", "denied", "unsupported", "verification"}


def active(db, campaign):
    row = db.execute(
        """SELECT epoch,build,result FROM arc_environment_activation
           JOIN arc_environment USING(campaign,build) WHERE campaign=%s
           ORDER BY epoch DESC LIMIT 1""", (campaign,)
    ).fetchone()
    return row or dict(epoch=0, build=None, result=None)


def lock(db, campaign):
    if not db.execute("SELECT 1 FROM arc_campaign WHERE name=%s FOR NO KEY UPDATE", (campaign,)).fetchone():
        raise ValueError("unknown campaign")


def request(db, campaign, request_id, epoch, recipe):
    """Accept a resolved immutable recipe. Caller derives campaign from the active grant."""
    if type(epoch) is not int or epoch < 0 or not re.fullmatch("[a-f0-9]{64}", recipe):
        raise ValueError("invalid environment request")
    with db.transaction():
        lock(db, campaign)
        prior = db.execute(
            """SELECT build,recipe,parent_epoch FROM arc_environment_request
               JOIN arc_environment USING(campaign,build) WHERE campaign=%s AND request=%s""",
            (campaign, request_id),
        ).fetchone()
        if prior:
            if (prior["recipe"], prior["parent_epoch"]) != (recipe, epoch):
                raise ValueError("request already bound")
            return prior["build"]
        if active(db, campaign)["epoch"] != epoch:
            raise ValueError("inspect the active generation before requesting tools")
        matching = db.execute(
            """SELECT build FROM arc_environment WHERE campaign=%s AND parent_epoch=%s
               AND recipe=%s AND state <> 'failed'""", (campaign, epoch, recipe)
        ).fetchone()
        if matching:
            build = matching["build"]
        else:
            build = uuid4()
            db.execute(
                """INSERT INTO arc_environment(campaign,build,parent_epoch,recipe,state)
                   VALUES (%s,%s,%s,%s,'requested')""", (campaign, build, epoch, recipe)
            )
        db.execute("INSERT INTO arc_environment_request VALUES (%s,%s,%s)", (campaign, request_id, build))
        return build


def advance(db, campaign, build, expected, *, evidence=None, failure=None):
    """Trusted verifier only. Seal one transition, checking the stage under lock."""
    if expected not in NEXT or (failure is not None and failure not in FAILURES):
        raise ValueError("invalid environment transition")
    state = "failed" if failure else NEXT[expected]
    if state == "ready":
        if (not isinstance(evidence, dict) or set(evidence) != {"recipe", "userspace", "proof"}
                or not all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in evidence.values())):
            raise ValueError("invalid environment evidence")
    elif evidence is not None:
        raise ValueError("unexpected evidence")
    with db.transaction():
        lock(db, campaign)
        row = db.execute(
            """UPDATE arc_environment SET state=%s,result=%s,failure=%s,updated=now()
               WHERE campaign=%s AND build=%s AND state=%s AND recipe=coalesce(%s,recipe)
               RETURNING state""",
            (state, Jsonb(evidence) if evidence else None, failure, campaign, build,
             expected, evidence["recipe"] if evidence else None),
        ).fetchone()
        if not row:
            raise ValueError("build stage or recipe changed")
        return state


def activate(db, campaign, epoch, build, *, rollback=False):
    """Append an activation under the same lock as research scheduling."""
    with db.transaction():
        lock(db, campaign)
        current = active(db, campaign)
        if current["epoch"] != epoch:
            raise ValueError("active generation changed")
        if current["build"] == build:
            return current
        row = db.execute(
            """SELECT parent_epoch FROM arc_environment WHERE campaign=%s AND build=%s AND state='ready'""",
            (campaign, build),
        ).fetchone()
        if not row:
            raise ValueError("verified environment required")
        if rollback:
            if not db.execute(
                "SELECT 1 FROM arc_environment_activation WHERE campaign=%s AND build=%s",
                (campaign, build),
            ).fetchone():
                raise ValueError("rollback requires a previously active generation")
        elif row["parent_epoch"] != epoch:
            raise ValueError("rebuild against the current generation")
        db.execute("INSERT INTO arc_environment_activation(campaign,epoch,build) VALUES (%s,%s,%s)",
                   (campaign, epoch + 1, build))
        return active(db, campaign)
