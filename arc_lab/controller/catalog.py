"""One short-lived Codex catalog per subscription image, shared by all editors."""

import os
from uuid import uuid4

from psycopg.types.json import Jsonb

from ..role_profiles import EFFORTS
from . import recovery, renew
from .live_jobs import refresh_job


def request(db):
    if not recovery.enabled():
        return dict(models=[])
    # NULL means pending. Cache failures briefly to bound Job creation.
    row = db.execute(
        """INSERT INTO arc_catalog AS c(image,operation) VALUES (%s,%s)
           ON CONFLICT (singleton) DO UPDATE SET image=excluded.image,
               operation=excluded.operation, uid=NULL, models=NULL, efforts=NULL, updated=now()
           WHERE c.image<>excluded.image OR c.updated < now() - CASE
               WHEN c.models IS NULL THEN interval '3 minutes'
               WHEN cardinality(c.models)=0 THEN interval '30 seconds'
               ELSE interval '15 minutes' END
           RETURNING models, efforts""",
        (os.environ["ARC_SUBSCRIPTION_IMAGE"], uuid4()),
    ).fetchone()
    row = row or db.execute("SELECT models, efforts FROM arc_catalog").fetchone()
    if not row.get("efforts"):
        row.pop("efforts", None)
    return row


def check_efforts(db, selections, unchanged):
    """Validate changes against the current subscription without starting a Job."""
    row = db.execute(
        """SELECT efforts FROM arc_catalog WHERE image=%s AND efforts IS NOT NULL
        AND updated >= now()-interval '15 minutes'""",
        (os.getenv("ARC_SUBSCRIPTION_IMAGE"),),
    ).fetchone()
    if not row:
        return
    for role, profile in selections.items():
        if profile == unchanged.get(role):
            continue
        levels = row["efforts"].get(profile["model"])
        if levels and profile["effort"] not in levels:
            raise ValueError(
                "Choose a supported reasoning level for " + profile["model"]
            )


def tick(leader):
    if not recovery.enabled() or not getattr(leader.backend, "live", None):
        return False
    db = leader.db
    with db.transaction():
        leader.fence()
        row = db.execute("""SELECT *, updated < now()-interval '2 minutes' AS stale
               FROM arc_catalog WHERE models IS NULL FOR UPDATE""").fetchone()
        if not row:
            return False
        op = row["operation"]
        uid = row["uid"]
        if (
            row["stale"]
            or row["image"] != os.environ["ARC_SUBSCRIPTION_IMAGE"]
            or (
                uid is None
                and db.execute(
                    """SELECT 1 FROM arc_work WHERE state IN
                       ('reserved','dispatching','submitted') AND spec ? 'live' LIMIT 1"""
                ).fetchone()
            )
        ):
            db.execute("UPDATE arc_catalog SET models='{}',updated=now()")
            return False
        if uid is None:
            # Persist dispatch intent. After interruption only observe this Job.
            db.execute("UPDATE arc_catalog SET uid=''")
    runtime = leader.backend.live.agent
    job = refresh_job(row["image"], str(op), catalog=True)
    models, efforts = None, {}
    if uid is None:
        uid = runtime.dispatch(job) or ""
    else:
        state, uid, result = runtime.observe(job, uid)
        if state == "submitted":
            return True
        models = []
        if (
            state == "completed"
            and result
            and result.get("binding") == job["metadata"]["annotations"]["arc.io/spec"]
            and isinstance(result.get("models"), list)
            and all(map(renew.valid_model, result["models"]))
        ):
            models = result["models"]
            advertised = result.get("efforts")
            if isinstance(advertised, dict):
                for model in [*models, "subscription-default"]:
                    options = advertised.get(model)
                    if isinstance(options, list):
                        valid = [level for level in EFFORTS if level in options]
                        if valid:
                            efforts[model] = valid
    with db.transaction():
        leader.fence()
        db.execute(
            "UPDATE arc_catalog SET uid=%s,models=%s,efforts=%s,updated=now() WHERE operation=%s",
            (uid, models, Jsonb(efforts) if efforts else None, op),
        )
    return models is None
