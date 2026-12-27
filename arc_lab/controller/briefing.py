"""Read-only campaign projections and receipt-backed agent assessments."""

from . import graph


def migrate(db):
    # An indexed projection covers both historical and future records. It
    # doesn't create work, alter campaigns, or promote a result to a claim.
    db.execute(
        """CREATE INDEX IF NOT EXISTS arc_activity_records
        ON arc_node(campaign,id DESC)
        WHERE kind NOT IN ('knowledge_ref','knowledge_source');
        CREATE OR REPLACE VIEW arc_awaiting_assessment AS
        SELECT n.campaign,n.id,n.kind,n.title,n.created FROM arc_node n
        WHERE (n.kind='evaluation' AND n.author='evaluator' AND n.evidence IS NOT NULL
             OR n.kind IN ('finding','conclusion') AND n.author IN ('mastermind','worker')
                AND EXISTS (SELECT 1 FROM arc_edge e JOIN arc_node r
                    ON r.campaign=e.campaign AND r.id=e.target
                    WHERE e.campaign=n.campaign AND e.source=n.id AND e.relation='derived_from'
                    AND r.operation=n.operation AND r.kind IN ('decision','report')
                    AND r.status='finished' AND r.evidence IS NOT NULL))
        AND NOT EXISTS (SELECT 1 FROM arc_edge e JOIN arc_node b
            ON b.campaign=e.campaign AND b.id=e.source
            WHERE e.campaign=n.campaign AND e.target=n.id AND e.relation='assesses'
            AND b.kind='briefing' AND b.author='analist')"""
    )


def pending(db, campaign):
    return db.execute(
        """SELECT id,kind,left(title,120) title FROM arc_awaiting_assessment
           WHERE campaign=%s ORDER BY id LIMIT 12""",
        (campaign,),
    ).fetchall()


def validate(db, campaign, author, item):
    if author not in ("mastermind", "analist"):
        raise ValueError("invalid author")
    for key in set(item["sources"]):
        graph.lookup(db, campaign, key)
    reviewed = set(item.get("reviewed", []))
    if reviewed and (
        author != "analist"
        or not reviewed.issubset(item["sources"])
        or reviewed
        != {
            r["id"]
            for r in db.execute(
                "SELECT id FROM arc_awaiting_assessment WHERE campaign=%s AND id=ANY(%s)",
                (campaign, list(reviewed)),
            )
        }
    ):
        raise ValueError("invalid assessment")


def save(db, w, author, item, report):
    c = w["campaign"]
    validate(db, c, author, item)
    spec = w["spec"]
    key = graph.node(
        db,
        c,
        "briefing",
        item["headline"],
        item["assessment"],
        author=author,
        operation=w["operation"],
        metadata=dict(
            next_step=item["next_step"],
            base=spec["snapshot"]["base"],
            revision=spec["revision"],
            sources=item["sources"],
            concern=item.get("concern"),
        ),
    )
    graph.edge(db, c, key, report, "derived_from")
    for target in set(item["sources"]):
        graph.edge(
            db,
            c,
            key,
            target,
            "assesses" if target in item.get("reviewed", []) else "cites",
        )


def attach(db, campaigns):
    """Keep the summary independent of the dashboard's trial-history cursor."""
    grouped = {c["name"]: {} for c in campaigns}
    # Read a bounded set per kind via arc_recent. Sparse Analist reviews and
    # old decisions must survive an arbitrarily long tail of unrelated work.
    for row in db.execute(
        """
        SELECT c.name,n.id,n.kind,n.author,n.status,n.created,left(n.title,300) title,
          CASE WHEN n.kind IN ('briefing','conclusion','finding','summary','report','decision')
                 THEN left(n.body,900) END body,
          CASE WHEN n.kind='briefing' THEN n.metadata END details
        FROM arc_campaign c
        CROSS JOIN (VALUES ('evaluation',NULL),('finding',NULL),('acceptance',NULL),
             ('conclusion',NULL),('implementation',NULL),('investigation',NULL),
             ('report',NULL),('decision',NULL),('guidance',NULL),('diagnostic',NULL),
             ('briefing','analist'),('briefing','mastermind'),('report','analist'),
             ('decision','mastermind')) s(kind,role)
        CROSS JOIN LATERAL (
            SELECT id,kind,author,status,created,title,body,metadata FROM arc_node
            WHERE campaign=c.name AND kind=s.kind AND (s.role IS NULL OR
                author=s.role AND (kind='briefing' OR status='finished' AND body<>''))
            ORDER BY id DESC LIMIT CASE WHEN s.role IS NULL THEN 6 ELSE 1 END
        ) n ORDER BY n.id DESC"""
    ):
        entry = grouped.get(row.pop("name"))
        if entry is None:
            continue
        kind, author = row["kind"], row["author"]
        if kind == "briefing" and author in ("mastermind", "analist"):
            existing = entry.get(author)
            if not existing or existing["kind"] not in ("briefing", "conclusion"):
                entry[author] = row
        if (kind == "conclusion" and author == "mastermind") or (
            kind == "decision"
            and author == "mastermind"
            and row["status"] == "finished"
            and row["body"]
        ):
            entry.setdefault("mastermind", row)
            if kind == "decision":
                entry.setdefault("latest_decision", row)
        if (
            kind == "report"
            and author == "analist"
            and row["status"] == "finished"
            and row["body"]
        ):
            entry.setdefault("analist", row)
            entry.setdefault("latest_review", row)
        recent = entry.setdefault("recent", [])
        if len(recent) < 6 and (not recent or recent[-1]["id"] != row["id"]):
            recent.append(row)
        if kind in ("evaluation", "finding", "acceptance", "conclusion"):
            results = entry.setdefault("results", [])
            if len(results) < 6:
                results.append(row)
    for c in campaigns:
        entry = grouped[c["name"]]
        # A later report can supersede the recommendation without replacing
        # the last explicit assessment or resolving a recorded concern.
        for role, key in (("mastermind", "latest_decision"), ("analist", "latest_review")):
            if key in entry and entry[key]["id"] <= entry[role]["id"]:
                del entry[key]
        c["briefing"] = entry
