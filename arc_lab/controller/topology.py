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
               WHERE n.campaign=%s ORDER BY n.id DESC LIMIT %s""",
            (campaign, NODE_LIMIT + 1),
        ).fetchall()
        truncated = len(nodes) > NODE_LIMIT
        if truncated:
            nodes.pop()
        edges = []
        if nodes:
            oldest = nodes[-1]["id"]
            edges = db.execute(
                """SELECT source,target,relation FROM arc_edge
                   WHERE campaign=%s AND source >= %s AND target >= %s
                   ORDER BY source DESC,target DESC,relation DESC LIMIT %s""",
                (campaign, oldest, oldest, EDGE_LIMIT + 1),
            ).fetchall()
            if len(edges) > EDGE_LIMIT:
                edges.pop()
                truncated = True
    return dict(
        campaign=campaign, version=1, nodes=nodes, edges=edges, truncated=truncated
    )
