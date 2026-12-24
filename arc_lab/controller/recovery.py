"""Single-attempt recovery of an existing subscription. No turn replay."""

import os
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from . import capacity
from .live_jobs import refresh_job


def enabled():
    return os.getenv("ARC_WORKSPACE_TRANSPORT") == "mounted-v1" and bool(
        os.getenv("ARC_SUBSCRIPTION_IMAGE")
    )


def view(db, profile):
    if not enabled():
        return None
    recent = db.execute("""SELECT status, observed, updated, updated>now()-interval '5 minutes' AS cooling
                 FROM arc_refresh ORDER BY updated DESC LIMIT 1""").fetchone()
    stamp = profile.get("updated")
    same = recent and recent["observed"] == stamp
    retry = (
        profile["status"] in ("expired_session", "login_required")
        and profile.get("state") == "failed"
    )
    if recent and recent["status"] in ("queued", "submitted"):
        return dict(status=recent["status"], allowed=False)
    if not retry:
        return None
    if profile["status"] == "expired_session" and not same:
        return dict(status="renewing", allowed=False, observed=str(stamp))
    return dict(
        status=recent["status"] if same else None,
        observed=str(stamp),
        allowed=not (
            recent
            and recent["cooling"]
            or same
            and recent["status"] in ("account_detected", "login_required", "blocked")
        ),
    )


def request(db, data, source):
    if (
        set(data) != {"request", "observed"}
        or not enabled()
        or not isinstance(data["request"], str)
        or not isinstance(data["observed"], str)
    ):
        raise ValueError("refresh unavailable")
    ref = UUID(data["request"])
    with db.transaction():
        db.execute("SELECT generation FROM arc_version FOR UPDATE")
        existing = db.execute(
            "SELECT observed,status FROM arc_refresh WHERE request=%s", (ref,)
        ).fetchone()
        if existing:
            if str(existing["observed"]) != data["observed"]:
                raise ValueError("request already used")
            return dict(status=existing["status"])
        profile = capacity.profile(db)
        current = view(db, profile)
        if (
            not current
            or not current["allowed"]
            or current["observed"] != data["observed"]
        ):
            raise ValueError("session state changed or recovery blocked")
        body = refresh_job(os.environ["ARC_SUBSCRIPTION_IMAGE"], str(ref))
        db.execute(
            """INSERT INTO arc_refresh(request,observed,source,job,status)
                     VALUES(%s,%s,%s,%s,'queued')""",
            (ref, profile["updated"], source, Jsonb(body)),
        )
        return dict(status="queued")


def tick(leader):
    db = leader.db
    with db.transaction():
        leader.fence()
        row = db.execute("""SELECT *,updated<now()-interval '5 minutes' AS stale
                           FROM arc_refresh WHERE status IN ('queued','submitted')""").fetchone()
        if not row:
            if not enabled() or not getattr(leader.backend, "live", None):
                return False
            profile = capacity.profile(db)
            if (
                profile["status"] != "expired_session"
                or profile.get("state") != "failed"
            ):
                return False
            observed = profile["updated"]
            # A settled failure gets one silent attempt. Any previous intent,
            # including a lost POST or an operator request, precludes replay.
            if db.execute(
                "SELECT 1 FROM arc_refresh WHERE observed=%s", (observed,)
            ).fetchone():
                return False
            ref = uuid4()
            job = refresh_job(os.environ["ARC_SUBSCRIPTION_IMAGE"], str(ref))
            db.execute(
                """INSERT INTO arc_refresh(request,observed,source,job,status)
                   VALUES (%s,%s,'automatic',%s,'queued')""",
                (ref, observed, Jsonb(job)),
            )
            return True
        if not enabled():
            return True
        runtime = leader.backend.live.agent
        job = row["job"]
        if row["status"] == "queued":
            current = capacity.profile(db)
            if (
                row["stale"]
                or current.get("updated") != row["observed"]
                or current.get("state") != "failed"
                or current.get("status") not in ("login_required", "expired_session")
                or job
                != refresh_job(
                    os.environ["ARC_SUBSCRIPTION_IMAGE"], str(row["request"])
                )
            ):
                db.execute(
                    "UPDATE arc_refresh SET status='blocked',updated=now() WHERE request=%s",
                    (row["request"],),
                )
                return False
            db.execute(
                "UPDATE arc_refresh SET status='submitted',updated=now() WHERE request=%s",
                (row["request"],),
            )
    # Persist intent before dispatch. On loss only observe the original Job.
    if row["status"] == "queued":
        uid = runtime.dispatch(job)
        state = "submitted"
    else:
        state, uid, result = runtime.observe(job, row["uid"])
        if state == "submitted":
            return True
        result = result or {}
        status = result.get("status")
        state = (
            status
            if state == "completed"
            and result.get("binding") == job["metadata"]["annotations"]["arc.io/spec"]
            and status in ("account_detected", "login_required", "blocked")
            else "unavailable"
        )
    with db.transaction():
        leader.fence()
        db.execute(
            "UPDATE arc_refresh SET uid=%s,status=%s,updated=now() WHERE request=%s",
            (uid, state, row["request"]),
        )
    return True
