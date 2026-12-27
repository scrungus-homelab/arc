"""Deterministic, campaign-locked scheduling. No external calls in admission."""

import os


def supported():
    return 2 if os.getenv("ARC_SUBSCRIPTION_SLOTS") == "2" else 1


def limit(row, policy):
    maximum = supported()
    requested = policy.get("concurrency", row["config"].get("concurrency", "auto"))
    return maximum if requested == "auto" else min(requested, maximum)


def occupied(db, name):
    return db.execute(
        """SELECT lane,state,evaluating,reserved_tokens,operation
        FROM arc_work WHERE campaign=%s AND state NOT IN ('finished','failed')""",
        (name,),
    ).fetchall()


def balance(c):
    return (
        min(c["budget"], c["ceiling"] if c.get("ceiling") is not None else c["budget"])
        - c["spent"]
        - c.get("chat_reserved", 0)
    )


def available(c, work):
    return max(0, balance(c) - sum(w["reserved_tokens"] for w in work))


def fleet(db):
    return db.execute("""SELECT bool_or(state='unknown') AS unresolved,
                  count(*) FILTER (WHERE state IN ('dispatching','submitted')) AS busy
           FROM arc_turn WHERE slot IN ('subscription','subscription:2')
           AND state IN ('dispatching','submitted','unknown')""").fetchone()


def capacity(db, c, p):
    return capacity_status(
        c,
        p,
        occupied(db, c["name"]),
        fleet(db),
        c["name"] in waiting_for_dependencies(db, c["name"]),
    )


def capacity_status(c, p, active, shared, waiting_on_dependencies):
    reserved = sum(x["reserved_tokens"] for x in active)
    busy = sum(
        x["lane"] in ("mastermind", "worker", "analist")
        and not x["evaluating"]
        for x in active
    )
    grades = [x for x in active if x["lane"] == "grade" or x["evaluating"]]
    free = available(c, active)
    waiting = None
    if any(x["state"] == "unknown" for x in active):
        waiting = "Waiting for usage reconciliation"
    elif c.get("desired") != "running":
        waiting = "Campaign " + c.get("desired", "paused")
    elif free <= 0:
        waiting = "Insufficient unreserved tokens"
    elif busy >= limit(c, p):
        waiting = "All campaign inference slots occupied"
    elif any(not x["evaluating"] for x in grades):
        waiting = "Preparing evaluation"
    elif shared["unresolved"]:
        waiting = "Waiting for shared usage reconciliation"
    elif shared["busy"] >= supported():
        waiting = "Waiting for shared inference capacity"
    elif not active and waiting_on_dependencies:
        waiting = "Waiting for dependencies"
    return dict(
        waiting=waiting,
        budget=c["budget"],
        ceiling=c.get("ceiling"),
        spent=c["spent"],
        reserved=reserved + c.get("chat_reserved", 0),
        available=free,
        research_reserved=reserved,
        chat_reserved=c.get("chat_reserved", 0),
        inference=dict(
            configured=c["config"].get("concurrency", "auto"),
            effective=limit(c, p),
            occupied=busy,
        ),
        evaluations=dict(
            running=sum(x["state"] == "submitted" for x in grades),
            queued=sum(x["state"] != "submitted" for x in grades),
        ),
    )


ENV_READY = """(f.environment_requirements='[]' OR EXISTS (
    SELECT FROM arc_environment_current env WHERE env.campaign=f.campaign
    AND env.inventory @> f.environment_requirements))"""

GOAL_READY = """(f.goal IS NULL OR EXISTS (SELECT FROM arc_agenda a
     WHERE a.campaign=f.campaign AND a.focus=f.goal AND a.waiting IS NULL))"""

READY = f"""
        {GOAL_READY} AND {ENV_READY} AND
        (t.purpose IS DISTINCT FROM 'analist' OR NOT EXISTS (
          SELECT FROM arc_work w WHERE w.campaign=f.campaign AND w.lane='analist'
          AND w.state NOT IN ('finished','failed')))
        AND NOT EXISTS (SELECT FROM arc_edge e JOIN arc_frontier d ON d.id=e.target
          WHERE e.source=f.id AND e.relation='depends_on' AND d.status<>'completed')
"""


def waiting_for_dependencies(db, name=None):
    return {
        row["campaign"]
        for row in db.execute(
            """SELECT f.campaign FROM arc_frontier f
        LEFT JOIN arc_method_task t ON t.campaign=f.campaign AND t.investigation=f.id
        WHERE f.status='queued' AND (%s::text IS NULL OR f.campaign=%s)
        GROUP BY f.campaign HAVING NOT bool_or(""" + READY + ")",
            (name, name),
        )
    }


def ready(db, name, lock=True):
    return db.execute(
        """SELECT f.id,coalesce(t.purpose,'worker') AS purpose
        FROM arc_frontier f LEFT JOIN arc_method_task t ON t.campaign=f.campaign AND t.investigation=f.id
        WHERE f.campaign=%s AND f.status='queued' AND
        """
        + READY
        + """
        ORDER BY f.priority DESC,f.id LIMIT 2"""
        + (" FOR UPDATE OF f" if lock else ""),
        (name,),
    ).fetchall()


def parent(db, c, investigation):
    # Only an approved, successfully collected director may seed a sibling.
    return db.execute(
        """SELECT w.operation, w.spec->'snapshot' AS snapshot
        FROM arc_work w JOIN arc_turn t USING(operation)
        JOIN arc_upstream u ON u.campaign=w.campaign
        JOIN arc_node proposed ON proposed.campaign=w.campaign AND proposed.id=%s
        WHERE w.campaign=%s AND t.role='mastermind' AND t.state='finished'
          AND w.spec->>'revision'=%s AND w.spec#>>'{snapshot,base}'=u.research
          AND w.spec#>>'{snapshot,main}'=u.observed
          AND w.state NOT IN ('failed','unknown')
        ORDER BY (w.operation=proposed.operation) DESC NULLS LAST,w.created DESC LIMIT 1""",
        (investigation, c["name"], str(c["approved"])),
    ).fetchone()


def signals(db, c, seen, idle):
    # Ordinary tool writes never buy a turn. A group waits for its last
    # member, including evaluation. Idle fallback consumes suppressed reports.
    return db.execute(
        """SELECT n.id,n.author,n.kind FROM arc_node n
       LEFT JOIN arc_work w ON w.operation=n.operation
       WHERE n.campaign=%s AND n.id>%s AND n.author NOT IN ('mastermind','import') AND (
         (n.author='operator' AND NOT n.metadata ? 'challenge')
         OR (n.metadata->>'attention'='requested' AND EXISTS (
            SELECT FROM arc_edge e JOIN arc_frontier f ON f.id=e.target
            WHERE e.source=n.id AND e.relation='affects' AND f.status IN ('active','queued') AND f.cancellation IS NULL))
         OR (n.kind='control' AND n.metadata ? 'challenge' AND EXISTS (
           WITH RECURSIVE relevant(id) AS (
             SELECT id FROM arc_frontier WHERE campaign=n.campaign AND status='active' AND cancellation IS NULL
             UNION SELECT e.target FROM arc_edge e JOIN relevant r ON e.source=r.id WHERE e.relation='depends_on')
           SELECT FROM relevant r JOIN arc_edge e ON e.source=r.id WHERE e.target::text=n.metadata->>'challenge'))
         OR n.kind IN ('diagnostic','constraint','measurement','method_decision','batch_complete') AND n.author IN ('controller','evaluator')
         OR n.kind IN ('report','evaluation') AND NOT n.metadata ? 'yielded' AND n.author IN ('worker','analist','evaluator') AND (
           %s OR (w.spec#>>'{plan,metadata,wake_policy,batch}' IS NULL AND
           coalesce(w.spec#>>'{plan,metadata,wake_policy,on_completion}','true')='true')))
       ORDER BY n.author='operator' DESC,n.id DESC LIMIT 1""",
        (c["name"], seen, idle),
    ).fetchone()


def settled_repeat(db, c, task, notice, seen, origin, status="queued"):
    """Only a settled, same-target repeat from the planner's own review.

    The campaign lock spans selection and reservation. Allowlist the entire
    unseen sequence, including records hidden behind the newest signal.
    Any extra record (even a briefing) leaves judgement with the planner.
    """
    if not origin or notice["author"] != "analist" or notice["kind"] != "report":
        return False
    name, op = c["name"], origin["operation"]
    rows = db.execute(
        """SELECT id,kind,author,status,operation FROM arc_node
           WHERE campaign=%s AND id>%s ORDER BY id LIMIT 5""",
        (name, seen),
    ).fetchall()
    if any(r["operation"] != op for r in rows) or [
        (r["kind"], r["author"], r["status"]) for r in rows
    ] != [
        ("decision", "mastermind", "finished"),
        ("investigation", "controller", "recorded"),
        ("report", "analist", "finished"),
        ("investigation", "analist", "recorded"),
    ]:
        return False
    if rows[2]["id"] != notice["id"] or rows[3]["id"] != task["id"]:
        return False
    return bool(db.execute(
        """SELECT 1 FROM arc_work w
        JOIN arc_turn t ON t.operation=w.operation AND t.role='worker' AND t.state='finished'
        JOIN arc_agenda a ON a.campaign=w.campaign
        JOIN arc_frontier f ON f.campaign=w.campaign AND f.operation=w.operation
        JOIN arc_frontier r ON r.campaign=w.campaign AND r.id=%s
        JOIN arc_method_task m ON m.campaign=w.campaign AND m.investigation=f.id
        JOIN arc_method_task n ON n.campaign=w.campaign AND n.investigation=r.id
        JOIN arc_edge x ON x.source=f.id AND x.relation='investigates'
        JOIN arc_edge y ON y.source=r.id AND y.relation='investigates' AND y.target=x.target
        WHERE w.operation=%s AND w.campaign=%s AND w.state='finished' AND w.cancel_reason IS NULL
          AND w.spec->>'methodology'='analist' AND w.spec->>'intent_epoch'=%s
          AND w.spec#>>'{agenda,revision}'=a.revision::text AND a.waiting IS NULL
          AND a.review_operation IS NULL AND a.focus=f.goal AND f.goal=r.goal
          AND f.id=%s AND f.status='completed' AND f.cancellation IS NULL
          AND r.status=%s AND r.cancellation IS NULL
          AND m.purpose='analist' AND n.purpose='replication'
          AND m.approval=n.approval AND n.approval=%s""",
        (task["id"], op, name, str(c.get("intent_epoch")), rows[1]["id"], status, c["approved"]),
    ).fetchone())


def repeat_current(db, c, spec):
    """Recheck under the dispatch lock before issuing an independent repeat."""
    if spec.get("methodology") != "replication" or not spec.get("planner"):
        return True
    cursor = db.execute(
        "SELECT seen FROM arc_cursor WHERE campaign=%s AND approval=%s",
        (c["name"], c["approved"]),
    ).fetchone()
    if not cursor:
        return False
    notice = signals(db, c, cursor["seen"], False)
    if not notice:
        return True
    origin = parent(db, c, spec["plan"]["id"])
    return (
        origin is not None and str(origin["operation"]) == spec["planner"]
        and balance(c) > spec["turn_reserve"]
        and not ready(db, c["name"])
        and settled_repeat(db, c, spec["plan"], notice, cursor["seen"], origin, "active")
    )


def choose(db, c, p):
    name = c["name"]
    active = occupied(db, name)
    if any(
        x["state"] == "unknown"
        or (x["lane"] == "grade" and not x["evaluating"])
        for x in active
    ):
        return
    if sum(x["lane"] != "grade" for x in active) >= limit(c, p):
        return
    cursor = db.execute(
        "SELECT * FROM arc_cursor WHERE campaign=%s AND approval=%s",
        (name, c["approved"]),
    ).fetchone()
    budget = balance(c) - sum(x["reserved_tokens"] for x in active)
    queue = ready(db, name)

    def admission(reason):
        # ready() returns at most two candidates. Preserve this as a lower bound.
        return dict(
            reason=reason, ready_sample=len(queue), seen=cursor["seen"] if cursor else None
        )

    planning = any(x["lane"] == "mastermind" for x in active)
    notice = (
        signals(db, c, cursor["seen"], not active and not queue) if cursor else None
    )
    agenda = db.execute(
        "SELECT * FROM arc_agenda WHERE campaign=%s", (name,)
    ).fetchone()
    if agenda and agenda["waiting"] and not notice:
        return
    if agenda and not active and not queue and cursor and not notice:
        # A single funded review may repair an idle cursor. Dependency waits
        # and unfinished pre-migration operations never buy polling turns.
        if (
            agenda["review_operation"]
            or db.execute(
                """SELECT 1 FROM arc_frontier WHERE campaign=%s AND status='queued'
               AND (goal IS NULL OR goal=%s) LIMIT 1""",
                (name, agenda["focus"]),
            ).fetchone()
        ):
            return
        return ("mastermind", None, None, budget, admission("idle_review"))
    prefer = bool(
        queue
        and cursor
        and (cursor["prefer_worker"] or budget == 1)
        and (not notice or notice["author"] != "operator")
    )
    origin = None
    coalesced = False
    if notice and queue and queue[0]["purpose"] == "replication":
        # A generic worker preference cannot suppress an objection or a
        # competing result. Leave room for a subsequent funded review.
        if (
            not active and len(queue) == 1 and limit(c, p) == 1
            and budget > estimate(db, name, p, budget, False)
        ):
            origin = parent(db, c, queue[0]["id"])
            coalesced = settled_repeat(db, c, queue[0], notice, cursor["seen"], origin)
        prefer = coalesced
    if not planning and (not cursor or notice and not prefer):
        reason = admission("initial" if not cursor else "signal")
        if notice:
            reason.update(node=notice["id"], kind=notice["kind"], author=notice["author"])
        return ("mastermind", None, None, budget, reason)
    if not queue or planning:
        return
    origin = origin or parent(db, c, queue[0]["id"])
    if not origin:
        if not active:
            return ("mastermind", None, None, budget, admission("refresh_parent"))
        return
    task = queue[0]
    return (
        "analist" if task["purpose"] == "analist" else "worker",
        task["id"],
        origin,
        budget,
        dict(
            admission("settled_repeat" if coalesced else "ready"),
            **({"deferred_report": notice["id"]} if coalesced else {}),
            investigation=task["id"],
            parent=str(origin["operation"]), purpose=task["purpose"],
        ),
    )


def estimate(db, name, policy, budget, planning):
    """Use recent verified usage to raise a low initial estimate."""
    recent = db.execute(
        """SELECT u.tokens FROM arc_turn t JOIN arc_work w USING(operation)
           JOIN arc_usage u ON u.campaign=w.campaign AND u.operation=t.operation::text||':'||t.role
           WHERE w.campaign=%s AND t.role=%s AND t.state='finished' AND u.tokens>0
           ORDER BY t.updated DESC LIMIT 8""", (name, "mastermind" if planning else "worker")
    ).fetchall()
    if recent:
        mean = sum(r["tokens"] for r in recent) // len(recent)
        policy = dict(policy, reserve=max(policy["reserve"], mean))
    return reserve_amount(policy, budget, planning)


def reserve_amount(p, budget, planning):
    count = 2 if planning and budget >= 2 else 1
    return max(0, min(p["reserve"], budget // count))


def refit(db, campaign, operation):
    """Under the campaign lock, shrink an unissued hold after sibling settlement."""
    rows = occupied(db, campaign["name"])
    left = balance(campaign)
    own = 0
    for row in rows:
        if str(row["operation"]) == str(operation):
            own = row["reserved_tokens"]
        else:
            left -= row["reserved_tokens"]
    amount = max(0, min(left, own))
    if amount != own:
        db.execute("UPDATE arc_work SET reserved_tokens=%s WHERE operation=%s", (amount, operation))
    return amount


AGENT_COLUMNS = """w.operation::text AS agent,w.lane AS role,w.state,
        (w.spec#>>'{plan,id}')::bigint AS investigation,w.spec#>>'{plan,title}' AS task,
        w.spec#>>'{snapshot,base}' AS base,w.spec#>'{plan,metadata,targets}' AS targets,
        w.reserved_tokens,w.cancel_reason IS NOT NULL AS cancelling,
        greatest(0,extract(epoch FROM now()-w.created)::int) AS elapsed_seconds"""


def dashboard_work(db):
    from collections import defaultdict

    by_campaign = defaultdict(list)
    for row in db.execute(
        "SELECT campaign, lane, evaluating, " + AGENT_COLUMNS + """
        FROM arc_work w WHERE w.state NOT IN ('finished','failed') ORDER BY w.created"""
    ):
        by_campaign[row.pop("campaign")].append(row)
    return by_campaign


def agents(db, name):
    return db.execute(
        "SELECT " + AGENT_COLUMNS + """
        FROM arc_work w WHERE campaign=%s AND w.state NOT IN ('finished','failed')
        ORDER BY w.created LIMIT 24""",
        (name,),
    ).fetchall()


def planning(db, campaign, spec, context):
    """Bounded hints for the planner. Never authorise a dispatch from a hint."""
    from .storage import encode

    name = campaign["name"]
    rows = agents(db, name)
    own = any(r["agent"] == spec["operation"] and r["role"] == "mastermind" for r in rows)
    others = [
        {k: r[k] for k in ("role", "state", "investigation", "targets", "cancelling")}
        for r in rows if r["agent"] != spec["operation"]
    ]
    complete = len(rows) < 24 and own
    while len(encode(others)) > 2048:
        others.pop()
        complete = False
    # The selected knowledge page prioritises relevance. No visible reviews
    # proves nothing if even one current claim is outside that page.
    selected = [item["id"] for item in context.get("knowledge", [])]
    coverage = db.execute(
        """SELECT NOT EXISTS (SELECT FROM arc_claim WHERE campaign=%s
                AND NOT (id=ANY(%s::bigint[]))) AS reviews_complete,
            EXISTS (SELECT FROM arc_node WHERE campaign=%s AND kind IN
                ('investigation','finding','failed_approach','hypothesis','implementation'))
                AS overlap_history""",
        (name, selected, name),
    ).fetchone()
    return dict(
        capacity=capacity(db, campaign, spec["live"]),
        includes_planner=own,
        assignments=others,
        assignments_complete=complete,
        assessments_complete=len(context.get("awaiting_assessment", [])) < 12
        and "awaiting_assessment" in context,
        **coverage,
    )
