"""Controller-owned recovery. Observations never authorise a turn or a write."""

from datetime import timedelta
import os
import random
import subprocess

# Fixed public explanations only. Never copy exception or receipt text into alerts.
CAUSES = {
    "receipt": ("arc", "Checking the original job for a verified receipt."),
    "identity": (
        "owner",
        "The Codex account changed. Review the account and resume explicitly.",
    ),
    "grading": (
        "arc",
        "The evaluator job failed. Retrying the same candidate in a fresh workspace.",
    ),
    "queue": (
        "arc",
        "Another campaign holds this repository. Waiting for its writer to finish.",
    ),
    "capacity": ("arc", "Waiting for an available worker or evaluator."),
    "direction": ("owner", "Open campaign chat to choose the next research goal."),
    "review_failed": (
        "owner",
        "The director returned no actionable plan. Review the last turn and give guidance in chat.",
    ),
    "evidence": ("arc", "Waiting for new evidence or a research direction."),
    "backoff": (
        "arc",
        "A metered turn failed. Waiting for the next permitted attempt.",
    ),
    "transport": (
        "arc",
        "A dependency is unavailable. ARC will recheck the original operation.",
    ),
    "github": ("arc", "GitHub is unavailable. ARC will check the repository again."),
    "access": ("owner", "Restore GitHub App access to the original repository."),
    "login": ("owner", "Reconnect Codex in this workspace."),
    "checking": ("arc", "Checking the Codex session."),
    "usage": (
        "admin",
        "Token usage is unverified. An administrator must reconcile the original receipt.",
    ),
    "publication": (
        "admin",
        "The research branch update is unconfirmed. ARC is checking the recorded commit.",
    ),
    "integrity": (
        "admin",
        "Evidence could not be verified. An administrator must inspect the original operation.",
    ),
    "runtime": (
        "admin",
        "Execution could not recover safely. An administrator must inspect the operation.",
    ),
    "policy": (
        "owner",
        "Campaign settings changed. Review the configuration before resuming.",
    ),
    "conflict": (
        "owner",
        "Research history diverged. Review the branch before continuing.",
    ),
    "budget": (
        "owner",
        "The remaining allowance cannot fund another trial. Change the budget and resume.",
    ),
    "stalled": (
        "admin",
        "An operation is overdue. ARC will continue checking its original job.",
    ),
    "legacy": (
        "admin",
        "A prior operation needs review. Automatic restart is disabled.",
    ),
}
PASSIVE = {
    "direction",
    "review_failed",
    "grading",
    "identity",
    "queue",
    "capacity",
    "evidence",
    "backoff",
    "login",
    "checking",
    "budget",
    "policy",
    "legacy",
    "stalled",
}
DELAYED = {"transport", "github", "capacity", "checking"}
SHARED = {"checking", "login", "capacity", "github", "transport", "usage"}


def delay(attempt, hint=0):
    seconds = min(900, 5 * 2 ** min(attempt, 8))
    return max(hint, min(900, random.randint(seconds, seconds + max(1, seconds // 5))))


def enqueue(db, incident, transition):
    db.execute(
        """INSERT INTO arc_alert(incident,transition,recipient)
        SELECT id,%s,responsible FROM arc_incident WHERE id=%s AND responsible!='arc'
        ON CONFLICT DO NOTHING""",
        (transition, incident),
    )


def observe(db, campaign, cause, *, operation=None, due=None, attempts=0, now=None):
    owner = CAUSES[cause][0]
    now = now or db.execute("SELECT now() t").fetchone()["t"]
    row = db.execute(
        """INSERT INTO arc_incident(campaign,epoch,cause,operation,responsible,
            opened,checked,next_check,attempts) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (campaign,cause,(coalesce(operation::text,''))) WHERE resolved IS NULL
        DO UPDATE SET checked=excluded.checked,next_check=excluded.next_check,
            attempts=greatest(arc_incident.attempts,excluded.attempts)
        RETURNING id,opened,escalated,responsible""",
        (
            campaign["name"],
            campaign["intent_epoch"],
            cause,
            operation,
            owner,
            now,
            now,
            due,
            attempts,
        ),
    ).fetchone()
    if row["escalated"] is None and (
        owner != "arc"
        or (cause in DELAYED and now - row["opened"] >= timedelta(minutes=30))
    ):
        db.execute(
            """UPDATE arc_incident SET escalated=%s,
            responsible=CASE WHEN responsible='arc' THEN 'admin' ELSE responsible END WHERE id=%s""",
            (now, row["id"]),
        )
        enqueue(db, row["id"], "attention")
    return row["id"]


def resolve(db, name, causes, *, operation=None, why="cleared"):
    rows = db.execute(
        """UPDATE arc_incident SET resolved=now(),resolution=%s,next_check=NULL
        WHERE campaign=%s AND cause=ANY(%s) AND operation IS NOT DISTINCT FROM %s::uuid
        AND resolved IS NULL RETURNING id""",
        (why, name, list(causes), operation),
    ).fetchall()
    for row in rows:
        db.execute(
            """UPDATE arc_alert SET status='cancelled'
            WHERE incident=%s AND status='pending'""",
            (row["id"],),
        )
        if db.execute(
            "SELECT 1 FROM arc_alert WHERE incident=%s AND status='queued'",
            (row["id"],),
        ).fetchone():
            enqueue(db, row["id"], "cleared")


def command(db, name, intent):
    db.execute(
        """UPDATE arc_campaign SET run_intent=%s,intent_epoch=intent_epoch+1,run_subject=NULL,identity_hold=false
        WHERE name=%s""",
        (intent, name),
    )
    resolve(db, name, PASSIVE - {"legacy"}, why="control")
    if intent != "running":
        db.execute(
            """UPDATE arc_work SET retry_at=NULL WHERE campaign=%s AND state='reserved'
               AND NOT EXISTS (SELECT FROM arc_review r WHERE r.operation=arc_work.operation)
               AND NOT EXISTS (SELECT FROM arc_turn t WHERE t.operation=arc_work.operation)""",
            (name,),
        )


def watch(leader, session, now=None, *, subject=None):
    """Only inspect local state. Runs even when the pairing gate prevents dispatch."""
    db = leader.db
    with db.transaction():
        leader.fence()
        now = now or db.execute("SELECT now() t").fetchone()["t"]
        # A long Retry-After must not postpone escalation.
        for item in db.execute(
            """UPDATE arc_incident SET escalated=%s,responsible='admin'
            WHERE id IN (SELECT id FROM arc_incident WHERE resolved IS NULL AND escalated IS NULL
                AND cause=ANY(%s) AND opened<=%s ORDER BY opened LIMIT 32 FOR UPDATE SKIP LOCKED)
            RETURNING id""",
            (now, list(DELAYED), now - timedelta(minutes=30)),
        ):
            enqueue(db, item["id"], "attention")
        leader.paired_subject = subject
        if session == "connected" and subject:
            # Do this before limiting the projection pass. Never let an older
            # run proceed on a newly paired account, even with a long queue.
            db.execute(
                """UPDATE arc_campaign SET desired='paused',activity='blocked',
                    approved=NULL,identity_hold=true,revision=revision+1,intent_epoch=intent_epoch+1
                WHERE mode='subscription' AND run_intent='running'
                AND run_subject<>%s AND NOT identity_hold""",
                (subject,),
            )
            db.execute(
                """UPDATE arc_campaign SET run_subject=%s
                WHERE mode='subscription' AND run_intent='running'
                AND run_subject IS NULL AND NOT identity_hold""",
                (subject,),
            )
        rows = db.execute(
            """SELECT c.*, EXISTS(SELECT FROM arc_cursor x
                WHERE x.campaign=c.name AND x.approval=c.approved AND NOT EXISTS
                (SELECT FROM arc_node n WHERE n.campaign=c.name AND n.id>x.seen
                 AND n.author<>'mastermind')) AS asleep
            FROM arc_campaign c WHERE mode='subscription' AND
            (run_intent='running' OR activity IN ('completed','blocked','login_required')
             OR blockers!='[]' OR EXISTS (SELECT FROM arc_incident WHERE campaign=c.name AND resolved IS NULL))
            ORDER BY recovery_checked NULLS FIRST,name LIMIT 32 FOR UPDATE OF c SKIP LOCKED"""
        ).fetchall()
        for row in rows:
            name = row["name"]
            db.execute(
                "UPDATE arc_campaign SET recovery_checked=%s WHERE name=%s", (now, name)
            )
            causes = {}
            running = row["run_intent"] == "running"
            work = db.execute(
                """SELECT operation,coalesce(submitted_since,updated) updated,retry_at,state,
                spec ? 'grade_retry' AS grading,
                CASE WHEN evaluating THEN 7200 ELSE greatest(420,coalesce((spec->'live'->>'timeout')::int,7200)+70) END deadline
                FROM arc_work WHERE campaign=%s AND state IN ('reserved','dispatching','submitted','unknown')""",
                (name,),
            ).fetchall()
            if (
                row["blockers"]
                and not db.execute(
                    """SELECT 1 FROM arc_incident
                    WHERE campaign=%s AND resolved IS NULL AND operation IS NOT NULL""",
                    (name,),
                ).fetchone()
            ):
                causes["legacy"] = None
            if (
                row["activity"] == "completed"
                and row["desired"] == "paused"
                and not db.execute(
                    "SELECT 1 FROM arc_cursor WHERE campaign=%s AND concluded", (name,)
                ).fetchone()
            ):
                causes["budget"] = None
            for closed in db.execute(
                """SELECT DISTINCT i.operation FROM arc_incident i JOIN arc_work w USING(operation)
                    WHERE i.campaign=%s AND i.resolved IS NULL AND i.cause=ANY(%s)
                    AND w.state IN ('finished','failed','unknown')""",
                (name, list(TRANSIENT)),
            ):
                resolve(db, name, TRANSIENT, operation=closed["operation"])
            if running:
                if (
                    session == "connected"
                    and row["activity"] == "waiting_login"
                    and row["desired"] == "running"
                ):
                    db.execute(
                        "UPDATE arc_campaign SET activity='running' WHERE name=%s",
                        (name,),
                    )
                if row["activity"] == "queued":
                    causes["queue"] = now + timedelta(seconds=2)
                if session != "connected" or row["activity"] == "login_required":
                    key = (
                        "checking"
                        if session in ("checking", "connecting", "disconnecting")
                        else "login"
                    )
                    causes[key] = now + timedelta(seconds=2)
                grade_wait = next(
                    (
                        w["retry_at"]
                        for w in work
                        if w["grading"]
                        and w["retry_at"]
                        and w["retry_at"] > now
                        and w["state"] == "reserved"
                    ),
                    None,
                )
                if grade_wait:
                    causes["grading"] = grade_wait
                elif row["activity"] == "waiting" or (
                    row["desired"] == "running"
                    and not row["asleep"]
                    and not work
                    and session == "connected"
                    and now - row["updated"] > timedelta(seconds=10)
                ):
                    causes["capacity"] = now + timedelta(seconds=2)
                if (
                    row["activity"] == "retrying"
                    and row["retry_at"]
                    and row["retry_at"] > now
                ):
                    causes["backoff"] = row["retry_at"]
                if not work and row["desired"] == "running":
                    status = db.execute(
                        """SELECT waiting,review_operation FROM arc_agenda
                        WHERE campaign=%s""",
                        (name,),
                    ).fetchone()
                    if status and status["waiting"]:
                        causes["direction"] = None
                    elif row["asleep"]:
                        if (
                            status
                            and status["review_operation"]
                            and not db.execute(
                                """SELECT 1 FROM arc_frontier f JOIN arc_agenda a USING(campaign)
                            WHERE f.campaign=%s AND f.status='queued' AND f.goal=a.focus""",
                                (name,),
                            ).fetchone()
                            and not db.execute(
                                "SELECT 1 FROM arc_upstream WHERE campaign=%s AND action='defer'",
                                (name,),
                            ).fetchone()
                        ):
                            causes["review_failed"] = None
                        else:
                            causes["evidence"] = None
                if row["identity_hold"]:
                    causes["identity"] = None
                elif row["activity"] == "blocked" and not row["blockers"]:
                    causes["policy"] = None
                if any(
                    w["state"] != "unknown"
                    and (
                        not w["retry_at"] or w["retry_at"] < now - timedelta(minutes=5)
                    )
                    and now - w["updated"]
                    > timedelta(seconds=int(w["deadline"] or 7200) + 300)
                    for w in work
                ):
                    causes["stalled"] = now + timedelta(seconds=2)
            resolve(db, name, PASSIVE - causes.keys())
            for cause, due in causes.items():
                observe(db, row, cause, due=due, now=now)


def attach(db, rows):
    active = db.execute("""SELECT i.*,
        (SELECT status FROM arc_alert a WHERE a.incident=i.id AND transition='attention') delivery
        FROM arc_incident i WHERE resolved IS NULL ORDER BY opened,id""").fetchall()
    for row in rows:
        if row["mode"] != "subscription":
            continue
        items = []
        for i in active:
            if i["campaign"] != row["name"]:
                continue
            items.append(
                dict(
                    id=i["id"],
                    cause=i["cause"],
                    message=CAUSES[i["cause"]][1],
                    responsible=i["responsible"],
                    attempts=i["attempts"],
                    delivery=(
                        "unavailable"
                        if i["delivery"] == "pending"
                        and os.getenv("ARC_ALERT_PULL")
                        not in ("both", i["responsible"])
                        else i["delivery"]
                    ),
                    since=i["opened"].isoformat(),
                    checked=i["checked"].isoformat(),
                    next_check=i["next_check"].isoformat() if i["next_check"] else None,
                )
            )
        intent = row["run_intent"]
        if row["activity"] == "completed" and not any(i["cause"] == "budget" for i in items):
            state = "completed"
        elif intent != "running":
            state = intent
        elif (
            row["blockers"]
            or row["activity"] in ("blocked", "login_required", "waiting_login")
            or any(i["responsible"] != "arc" for i in items)
        ):
            state = "needs attention"
        elif items or row["activity"] in ("waiting", "queued", "retrying"):
            state = "waiting"
        else:
            state = "running"
        row["recovery"] = dict(
            state=state,
            incidents=items,
            auto_resume=(
                intent == "running"
                and not row["blockers"]
                and (row["desired"] == "running" or row["activity"] == "queued")
            ),
        )


TRANSIENT = {"github", "transport", "access", "publication", "receipt"}


class ReceiptPending(OSError):
    """Only re-observe the journalled job."""


def defer(db, work, error, cause=None):
    op = work["operation"]
    c = db.execute(
        "SELECT * FROM arc_campaign WHERE name=%s FOR UPDATE", (work["campaign"],)
    ).fetchone()
    if not cause:
        cause = "receipt" if isinstance(error, ReceiptPending) else "transport"
        if (
            isinstance(error, subprocess.SubprocessError)
            and isinstance(getattr(error, "cmd", None), list)
            and error.cmd[:1] == ["git"]
        ):
            cause = "github"
        if (
            getattr(error, "code", None) in (401, 403, 404)
            and getattr(error, "filename", "")
            and str(error.filename).startswith("https://arc-git.")
        ):
            cause = "access"
    hint = getattr(error, "headers", {}) or {}
    hint = hint.get("Retry-After", "")
    wait = delay(
        work["retries"], int(hint) if str(hint).isdigit() and len(str(hint)) < 9 else 0
    )
    row = db.execute(
        """UPDATE arc_work SET retry_at=now()+make_interval(secs=>%s),
        retries=retries+1 WHERE operation=%s RETURNING retry_at,retries""",
        (wait, op),
    ).fetchone()
    resolve(db, c["name"], TRANSIENT - {cause}, operation=op, why="changed")
    observe(db, c, cause, operation=op, due=row["retry_at"], attempts=row["retries"])


def progress(leader, op):
    db = leader.db
    with db.transaction():
        leader.fence()
        row = db.execute(
            """UPDATE arc_work SET retries=0,retry_at=NULL
            WHERE operation=%s AND retries>0 AND (retry_at IS NULL OR retry_at<=now()
            OR state IN ('finished','failed','unknown')) RETURNING campaign""",
            (op,),
        ).fetchone()
        if row:
            resolve(db, row["campaign"], TRANSIENT, operation=op)


def drain_effects(leader):
    """Observe only previously journalled jobs and immutable publication attempts."""
    jobs = leader.db.execute("""SELECT DISTINCT w.operation FROM arc_work w
       JOIN arc_workspace s USING(operation)
       JOIN arc_workspace_event e USING(workspace)
       LEFT JOIN arc_turn t ON t.operation=w.operation AND t.role=s.role
       LEFT JOIN arc_review r ON r.operation=w.operation
       WHERE w.state IN ('submitted','dispatching') AND w.spec ? 'intent_epoch'
       AND (w.retry_at IS NULL OR w.retry_at<=now()) AND e.state='dispatching'
       AND (t.state IN ('dispatching','submitted') OR
            (s.role='grade' AND r.operation IS NOT NULL AND r.result IS NULL
             AND r.request->'metadata'->'annotations'->>'arc.io/spec'=s.manifest))
       ORDER BY w.operation LIMIT 4""").fetchall()
    for job in jobs:
        leader.backend.live.reconcile(leader, job["operation"], observe_only=True)
    row = leader.db.execute(
        """SELECT w.operation FROM arc_work w JOIN arc_review r USING(operation)
        WHERE r.publish_attempted AND r.publishing AND r.result IS NOT NULL
        AND w.state IN ('reserved','submitted','dispatching') AND (w.retry_at IS NULL OR w.retry_at<=now())
        AND EXISTS (SELECT 1 FROM arc_turn t WHERE t.operation=w.operation
                    AND t.role='worker' AND t.state='finished')
        AND EXISTS (SELECT 1 FROM arc_turn t JOIN arc_work planner USING(operation)
                    WHERE t.operation=coalesce((w.spec->>'planner')::uuid,w.operation)
                    AND planner.campaign=w.campaign AND t.role='mastermind' AND t.state='finished'
                    AND planner.spec->>'revision'=w.spec->>'revision')
        ORDER BY w.retry_at NULLS FIRST,w.created LIMIT 1"""
    ).fetchone()
    if row:
        leader.reconcile(row["operation"])


def cancel_unsubmitted(db, work, role, *, withdraw=False):
    """Under the work and campaign locks, prove no Job POST was authorised."""
    op = work["operation"]
    workspace = db.execute(
        """SELECT workspace FROM arc_workspace s
        WHERE operation=%s AND role=%s AND state IN ('allocated','preparing','sealed')
        AND NOT EXISTS (SELECT FROM arc_workspace_event e WHERE e.workspace=s.workspace
                        AND e.state='dispatching') FOR UPDATE""",
        (op, role),
    ).fetchone()
    if not workspace:
        return False
    db.execute(
        """UPDATE arc_turn SET state='failed',updated=now()
        WHERE operation=%s AND role=%s AND state='dispatching'""",
        (op, role),
    )
    if withdraw:
        # The caller closes the claim while preserving ownership and audit links.
        return True
    db.execute(
        "UPDATE arc_work SET state='failed',updated=now() WHERE operation=%s", (op,)
    )
    db.execute(
        """UPDATE arc_frontier SET revision=revision+1,status='paused',operation=NULL
               WHERE operation=%s""",
        (op,),
    )
    db.execute(
        "UPDATE arc_campaign SET activity=desired WHERE name=%s", (work["campaign"],)
    )
    return True
