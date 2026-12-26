"""Campaign-scoped coordination. The caller holds the campaign and turn locks."""

from .. import graph, scheduling
from ..workspace import require


def frontier(db, c, a):
    version = db.execute(
        """SELECT coalesce(sum(revision),0)::bigint AS revision FROM arc_frontier WHERE campaign=%s""",
        (c,),
    ).fetchone()["revision"]
    if a.get("snapshot", version) != version:
        return {"error": "frontier changed, refresh investigations.list"}
    rows = db.execute(
        """SELECT f.id,n.title,left(n.body,300) AS question,f.status,f.priority,f.revision,
        f.operation::text AS owner, f.cancellation, w.lane AS role,
        f.environment_requirements, f.environment_build::text,
        (f.status='queued' AND NOT ("""
        + scheduling.ENV_READY
        + """)) AS waiting_for_environment,
        w.spec#>>'{snapshot,base}' AS base,n.metadata->'targets' AS targets,
        n.metadata->>'expected_output' AS expected_output,
        w.lane='grade' AND f.status='active' AS awaiting_grade,
        ARRAY(SELECT d.id FROM arc_edge e JOIN arc_frontier d ON d.id=e.target
            WHERE e.source=f.id AND e.relation='depends_on' AND d.status<>'completed' ORDER BY d.id) AS blocked_by,
        ARRAY(SELECT r.id FROM arc_node r WHERE r.operation=f.operation AND r.kind IN ('report','implementation','evaluation') ORDER BY r.id DESC LIMIT 6) AS evidence,
        ARRAY(SELECT target FROM arc_edge WHERE campaign=f.campaign AND source=f.id AND relation='depends_on' ORDER BY target) AS dependencies
        FROM arc_frontier f JOIN arc_node n USING(campaign,id)
        LEFT JOIN arc_work w ON w.operation=f.operation
        WHERE f.campaign=%s AND f.id<%s AND f.status=coalesce(%s,f.status)
        ORDER BY f.id DESC LIMIT 13""",
        (c, a.get("before", 2**63 - 1), a.get("status")),
    ).fetchall()
    return dict(
        items=rows[:12],
        next_before=rows[11]["id"] if len(rows) > 12 else None,
        snapshot=version,
    )


def overlap(db, c, a):
    refs = set(a.get("hypothesis_ids", []))
    for ref in refs:
        require(graph.lookup(db, c, ref)["kind"] == "hypothesis")
    ids = set(a.get("artifact_ids", []))
    if ids:
        require(
            db.execute(
                "SELECT count(*) AS n FROM arc_worker_output WHERE campaign=%s AND id=ANY(%s) AND report IS NOT NULL",
                (c, list(ids)),
            ).fetchone()["n"]
            == len(ids)
        )
    rows = db.execute(
        """WITH proposed AS (SELECT to_tsvector('simple',%s) AS terms),
        hits AS (SELECT n.id,n.title,n.kind,coalesce(f.status,n.status) AS status,
        array_remove(ARRAY[
          CASE WHEN coalesce(n.metadata->'targets',n.metadata->'files') ?| %s::text[] THEN 'shared target' END,
          CASE WHEN EXISTS(SELECT FROM arc_edge e WHERE e.source=n.id AND e.campaign=n.campaign
                     AND e.target=ANY(%s::bigint[])) THEN 'shared hypothesis' END,
          CASE WHEN EXISTS(SELECT FROM jsonb_array_elements_text(n.metadata->'artifact_ids') v
                     WHERE v=ANY(%s::text[])) THEN 'shared artifact' END,
          CASE WHEN tsvector_to_array(terms) && tsvector_to_array(to_tsvector('simple',left(n.title||' '||n.body,2000))) THEN 'text match' END
        ],NULL) AS reasons
        FROM arc_node n CROSS JOIN proposed LEFT JOIN arc_frontier f USING(campaign,id)
        WHERE n.campaign=%s AND n.kind IN ('investigation','finding','failed_approach','hypothesis','implementation'))
        SELECT * FROM hits WHERE cardinality(reasons)>0 ORDER BY cardinality(reasons) DESC,
        status IN ('active','queued') DESC,id DESC LIMIT 12""",
        (
            a["title"],
            a.get("targets", []),
            list(refs),
            [str(i) for i in a.get("artifact_ids", [])],
            c,
        ),
    ).fetchall()
    return dict(matches=rows)


def cancel(db, t, a):
    name, key = t["campaign"], a["id"]
    row = db.execute(
        """UPDATE arc_frontier SET cancellation=%s,revision=revision+1,
        status=CASE WHEN status='queued' THEN 'exhausted' ELSE status END
        WHERE campaign=%s AND id=%s AND revision=%s AND status IN ('queued','active')
        AND cancellation IS NULL AND NOT EXISTS(SELECT FROM arc_review r WHERE r.operation=arc_frontier.operation AND r.publishing)
        RETURNING operation,status,revision""",
        (a["reason"], name, key, a["expected_revision"]),
    ).fetchone()
    if not row:
        return {"error": "cancellation conflict, refresh investigations.list"}, None
    draining = row["status"] == "active"
    if draining:
        require(
            db.execute(
                """UPDATE arc_work SET cancel_reason=%s WHERE operation=%s AND campaign=%s
            AND state IN ('reserved','dispatching','submitted') RETURNING operation""",
                (a["reason"], row["operation"], name),
            ).fetchone()
        )
    if not draining:
        graph.batch_review(db, name, key)
    event = graph.node(
        db,
        name,
        "decision",
        "Cancellation requested",
        a["reason"],
        author="mastermind",
        operation=t["operation"],
    )
    graph.edge(db, name, event, key, "cancels")
    return (
        dict(
            status="draining" if draining else "cancelled",
            id=key,
            revision=row["revision"],
        ),
        None,
    )


def escalate(db, t, a, author):
    c, source = t["campaign"], t["investigation"]
    require(t["role"] == "worker" and source and t["spec"]["plan"]["id"] == source)
    signal = a.pop("escalation")
    targets = sorted(set(signal["affects"]))
    require(targets and signal["reason"].strip())
    affected = db.execute(
        "SELECT id,status,cancellation FROM arc_frontier WHERE campaign=%s AND id=ANY(%s)",
        (c, targets),
    ).fetchall()
    require(len(affected) == len(targets))
    policy = t["spec"]["plan"]["metadata"].get("wake_policy", {})
    # One early notification per source investigation, including retries.
    prior = db.execute(
        """SELECT metadata FROM arc_node WHERE campaign=%s AND kind='finding'
        AND metadata->>'attention'='requested' AND metadata->>'source'=%s LIMIT 1""",
        (c, str(source)),
    ).fetchone()
    reason = "requested"
    if signal["category"] not in policy.get("early_escalations", []):
        reason = "category disabled"
    elif not any(
        x["status"] in ("active", "queued") and not x["cancellation"] for x in affected
    ):
        reason = "no active target"
    elif prior:
        reason = "already requested"
    key = graph.add(
        db,
        c,
        dict(a, kind="finding"),
        author,
        t["operation"],
        parent=source,
        signal=dict(source=source, attention=reason, **dict(signal, affects=targets)),
    )
    for target in targets:
        graph.edge(db, c, key, target, "affects")
    return dict(id=key, status="provisional", attention=reason), None
