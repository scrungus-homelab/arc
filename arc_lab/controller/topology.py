"""Small, read-only projection for the campaign renderer."""

NODE_LIMIT = 10_000
EDGE_LIMIT = 40_000


def snapshot(db, campaign):
    """Read the newest nodes and their induced edges at one database instant.

    Node IDs are globally unique and ordered, so the oldest selected ID
    bounds both endpoints within this campaign. No per-node lookups.
    """
    with db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        if not db.execute(
            "SELECT 1 FROM arc_campaign WHERE name=%s", (campaign,)
        ).fetchone():
            return None
        nodes = db.execute(
            """SELECT n.id,n.kind,n.status,coalesce(f.status='active',false) AS active
               FROM arc_node n LEFT JOIN arc_frontier f USING (campaign,id)
               WHERE n.campaign=%s AND n.kind<>'control' ORDER BY n.id DESC LIMIT %s""",
            (campaign, NODE_LIMIT + 1),
        ).fetchall()
        truncated = len(nodes) > NODE_LIMIT
        if truncated:
            nodes.pop()
        work = db.execute(
            """SELECT lane,evaluating,spec#>>'{plan,id}' AS target FROM arc_work
               WHERE campaign=%s AND state IN ('reserved','dispatching','submitted')
               AND cancel_reason IS NULL ORDER BY created""", (campaign,)
        ).fetchall()
        roles = []
        visible = {str(n["id"]): n for n in nodes}
        for item in work:
            role = "grading" if item["evaluating"] else {
                "grade": "grading", "mastermind": "planning", "analist": "analysis",
            }.get(item["lane"], "implementation")
            roles.append(role)
            if item["target"] in visible:
                visible[item["target"]]["active"] = True
            elif role == "planning" and nodes:
                # Planning reads the latest research before claiming a task.
                nodes[0]["active"] = True
        edges = []
        if nodes:
            oldest = nodes[-1]["id"]
            edges = db.execute(
                """SELECT source,target,relation FROM arc_edge
                   WHERE campaign=%s AND source >= %s AND target >= %s
                   AND NOT EXISTS (SELECT FROM arc_node n WHERE n.id IN (source,target)
                                   AND n.kind='control')
                   ORDER BY source DESC,target DESC,relation DESC LIMIT %s""",
                (campaign, oldest, oldest, EDGE_LIMIT + 1),
            ).fetchall()
            if len(edges) > EDGE_LIMIT:
                edges.pop()
                truncated = True
    return dict(
        campaign=campaign, version=1, nodes=nodes, edges=edges, truncated=truncated, roles=roles
    )
