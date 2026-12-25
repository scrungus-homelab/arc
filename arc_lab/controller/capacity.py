"""Read-only operational evidence. Do not send private turn payloads to the browser."""

import os

ACTIONS = {
    "login_required": "Verify the dedicated ChatGPT login.",
    "expired_session": "Renew the dedicated ChatGPT session.",
    "rate_limited": "Wait for the subscription limit to reset.",
    "provider_unavailable": "Check the provider proxy and connectivity.",
    "unverified": "No verified subscription turn is recorded.",
    "unknown": "Verify the original receipt before retrying.",
    "verified": "Last metered turn recorded.",
}


def profile(db):
    # Only an actual metered turn can establish prior provider availability.
    row = db.execute("""SELECT t.state,t.role,w.campaign,t.updated,
                t.receipt->>'provider_status' AS hint,
                (SELECT max(updated) FROM arc_turn WHERE slot IN ('subscription','subscription:2')
                  AND state IN ('finished','failed') AND receipt ? 'receipt'
                  AND coalesce(receipt->>'synthetic','false')='false') AS verified
              FROM arc_turn t JOIN arc_work w USING(operation)
              WHERE t.slot IN ('subscription','subscription:2') AND coalesce(t.receipt->>'synthetic','false')='false'
              ORDER BY (t.state='unknown') DESC,(t.state IN ('dispatching','submitted')) DESC,t.updated DESC LIMIT 1""").fetchone()
    if not row:
        return dict(status="unverified", action=ACTIONS["unverified"], verified=None)
    hint = row.pop("hint")
    status = "verified" if row["verified"] else "unverified"
    if row["state"] == "failed" and hint in ("login_required", "expired_session"):
        status = hint
    if row["state"] == "unknown":
        status = (
            hint
            if hint
            in (
                "login_required",
                "expired_session",
                "rate_limited",
                "provider_unavailable",
            )
            else "unknown"
        )
    action = ACTIONS[status]
    if row["state"] == "unknown":
        action += " Cost unresolved. Keep the profile blocked and reconcile the original receipt."
    return dict(row, status=status, action=action)


def gpu(db):
    return db.execute("""WITH timeline AS (
        SELECT operation,part,phase,observed,job_uid,
          CASE WHEN reason IN ('DeadlineExceeded','BackoffLimitExceeded','FailedCreate',
               'TemplateMismatch','IdentityMismatch','PodFailurePolicy','Evicted') THEN reason
               WHEN reason IS NOT NULL THEN 'Other' END AS reason,
          min(observed) FILTER (WHERE phase='queued') OVER w AS queued,
          min(observed) FILTER (WHERE phase<>'queued') OVER w AS released,
          row_number() OVER (PARTITION BY operation,part ORDER BY observed DESC) AS rank
        FROM arc_gpu_event WINDOW w AS (PARTITION BY operation,part)
    )
    SELECT campaign,part,phase,observed,timeline.job_uid,operation,reason,
      CASE WHEN state='finished' THEN evidence END AS receipt,
      extract(epoch FROM (coalesce(released,now())-queued))::int AS wait_seconds
    FROM timeline JOIN arc_work USING(operation)
    WHERE rank=1 ORDER BY observed DESC LIMIT 20""").fetchall()


def fleet(db):
    return db.execute("""SELECT clock_timestamp() AS observed,
        (SELECT count(*) FROM arc_turn WHERE state IN ('dispatching','submitted')) AS agents,
        (SELECT count(*) FROM arc_work WHERE state='reserved') AS reserved,
        (SELECT count(*) FROM arc_work WHERE state='unknown') AS unresolved,
        (SELECT extract(epoch FROM now()-min(created))::bigint FROM arc_work
         WHERE state='reserved') AS oldest_seconds,
        (SELECT sum(coalesce(w.spec->>'turn_reserve',w.spec->'live'->>'reserve')::bigint) FROM arc_turn t JOIN arc_work w USING(operation)
         WHERE t.slot IN ('subscription','subscription:2') AND t.state IN ('dispatching','submitted')) AS token_reservation
        """).fetchone()


def subscription_slot(db, policy):
    """Called under the leader fence before allocating a mounted workspace."""
    active = db.execute("""
        SELECT slot,state FROM arc_turn
        WHERE slot IN ('subscription','subscription:2')
          AND state IN ('dispatching','submitted','unknown')""").fetchall()
    # Unknown cost or identity still requires reconciliation. Never interrupt
    # a sibling already in flight, including after rollback to one slot.
    if any(row["state"] == "unknown" for row in active):
        return None
    if not active:
        return "subscription"
    if (
        os.getenv("ARC_SUBSCRIPTION_SLOTS") != "2"
        or policy.get("transport") != "mounted-v1"
        or not policy.get("image")
        or policy["image"] != os.getenv("ARC_SUBSCRIPTION_IMAGE")
    ):
        return None
    occupied = {row["slot"] for row in active}
    for name in ("subscription", "subscription:2"):
        if name not in occupied:
            return name
    return None
