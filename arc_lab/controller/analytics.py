"""Campaign analytics. A turn, a direction and an independent pass are distinct units."""


def profiles(db, campaign):
    # One row per worker investigation, including failed attempts before a pass.
    # Keep mixed profiles separate instead of crediting the final profile alone.
    return db.execute(
        """WITH outcomes AS (
            SELECT coalesce((w.spec->>'nomination')::uuid,n.operation) AS operation,
                   bool_or(n.status='passed') AS passed
            FROM arc_node n JOIN arc_work w ON w.operation=n.operation AND w.campaign=n.campaign
            WHERE n.campaign=%s AND n.kind='evaluation' AND n.author='evaluator'
              AND n.status IN ('passed','failed')
            GROUP BY 1
        ), attempts AS (
            SELECT a.*, o.passed, planner.tokens AS planning_tokens,
                CASE WHEN a.role IN ('worker','analist') THEN investigation END AS direction,
                CASE WHEN a.role='mastermind' OR investigation IS NULL THEN a.operation END AS single
            FROM arc_invocation a LEFT JOIN outcomes o USING(operation)
            LEFT JOIN arc_usage planner ON planner.campaign=a.campaign
                AND planner.operation=a.operation::text||':mastermind'
            WHERE a.campaign=%s AND a.state IN ('failed','finished','unknown')
        ), tasks AS (
            SELECT role,direction,single,
                CASE WHEN count(DISTINCT (requested_model,effort))>1 THEN 'mixed'
                     ELSE min(requested_model) END AS model,
                CASE WHEN count(DISTINCT (requested_model,effort))=1 THEN min(effort) END AS effort,
                count(*) AS attempts, count(*) FILTER (WHERE state='finished') AS finished,
                count(*) FILTER (WHERE state='failed') AS failed,
                count(*) FILTER (WHERE state='unknown') AS unresolved,
                count(*) FILTER (WHERE tokens IS NULL) AS missing,
                sum(tokens) AS tokens,
                sum(planning_tokens) AS planning, count(planning_tokens) AS planned, bool_or(passed) AS passed,
                sum((telemetry->>'weekly_points')::int) AS points,
                count(telemetry->>'weekly_points') AS samples,
                sum((telemetry->>'reconnects')::int) AS reconnects
            FROM attempts GROUP BY role,direction,single
        )
        SELECT role,model,effort,count(*) AS tasks,sum(attempts)::bigint AS attempts,
            sum(finished)::bigint AS finished,sum(failed)::bigint AS failed,
            sum(unresolved)::bigint AS unresolved,sum(missing)::bigint AS missing,
            sum(tokens)::bigint AS tokens,
            CASE WHEN role='worker' AND sum(planned)=sum(attempts) AND sum(missing)=0
                 THEN sum(tokens+planning)::bigint END AS combined_tokens,
            sum(points)::bigint AS points,
            sum(samples)::bigint AS samples,sum(reconnects)::bigint AS reconnects,
            count(passed) AS evaluated,count(*) FILTER (WHERE passed) AS passed
        FROM tasks GROUP BY role,model,effort ORDER BY role,model,effort""",
        (campaign, campaign),
    ).fetchall()


def attach(db, campaign, operations, nodes):
    rows = db.execute(
        """SELECT i.*,c.cpu_ns,c.wall_ms FROM arc_invocation i
        LEFT JOIN arc_compute c USING(operation,role)
        WHERE campaign=%s AND operation=ANY(%s) ORDER BY i.updated,i.role""",
        (campaign, operations),
    )
    from .research_steps import without_steps

    by_operation = {}
    for row in rows:
        by_operation.setdefault(row["operation"], []).append(without_steps(row))
    for node in nodes:
        if node["operation"] in by_operation:
            node["invocations"] = by_operation[node["operation"]]
