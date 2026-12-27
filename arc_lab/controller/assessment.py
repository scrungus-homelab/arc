"""Goal evidence is scoped to a campaign's approved policy, never publication authority."""

from .storage import approval_digest, digest, encode


def available(db, name, policy, method=None):
    """Only validated recipes matching the live grant are reusable."""
    rows = db.execute(
        """SELECT m.id,m.digest,m.revision,n.metadata
           FROM arc_method m JOIN arc_node n USING(campaign,id)
           WHERE m.campaign=%s AND m.tier='validated' AND n.metadata->>'policy'=%s
             AND (%s::bigint IS NULL OR m.id=%s) ORDER BY m.id DESC LIMIT 12""",
        (name, approval_digest(policy), method, method),
    ).fetchall()
    return [r for r in rows if digest(encode(r["metadata"])) == r["digest"]]


def recipe(db, name, policy, method):
    rows = available(db, name, policy, method)
    if not rows:
        raise ValueError("Evaluator is unavailable under this approval")
    return rows[0]


def prior_grades(db, name, spec):
    """Point to the base's publication and latest failed attempt, even off-page.

    The accepted base may belong to a different goal or approval. It describes
    provenance only. Never copy evaluator bodies, artifact contents or scores.
    """
    base = spec["snapshot"]["base"]
    rows = db.execute(
        """WITH accepted AS (
           SELECT g.id, a.id AS acceptance FROM arc_node a
           JOIN arc_edge e ON e.campaign=a.campaign AND e.source=a.id AND e.relation='derived_from'
           JOIN arc_node g ON g.campaign=a.campaign AND g.id=e.target AND g.operation=a.operation
           WHERE a.campaign=%s AND a.kind='acceptance' AND a.author='controller'
             AND a.status='accepted' AND a.body=%s AND g.metadata->>'head'=a.body
             AND g.status='passed'
           ORDER BY a.id DESC LIMIT 1
        ), failed AS (
           SELECT id, NULL::bigint AS acceptance FROM arc_node
           WHERE campaign=%s AND kind='evaluation' AND author='evaluator' AND status='failed'
             AND metadata->>'base'=%s AND metadata->>'approval'=%s
             AND metadata->>'stale'='false'
           ORDER BY id DESC LIMIT 1
        )
        SELECT g.id AS grade,g.status AS verdict,p.acceptance,
               g.metadata->'approval' AS approval,g.metadata->'goal' AS goal,
               i.id AS implementation,r.id AS report
        FROM (SELECT * FROM accepted UNION ALL SELECT * FROM failed) p
        JOIN arc_node g ON g.id=p.id
        JOIN arc_edge t ON t.campaign=g.campaign AND t.source=g.id AND t.relation='tests'
        JOIN arc_node i ON i.campaign=t.campaign AND i.id=t.target AND i.kind='implementation'
            AND i.author='worker'
        LEFT JOIN arc_edge d ON d.campaign=i.campaign AND d.source=i.id AND d.relation='derived_from'
        LEFT JOIN arc_node r ON r.campaign=d.campaign AND r.id=d.target AND r.kind='report'
            AND r.author='worker' AND r.operation=i.operation
        WHERE g.kind='evaluation' AND g.author='evaluator' AND g.evidence IS NOT NULL
          AND g.metadata->>'stale'='false'
        ORDER BY g.id DESC LIMIT 2""",
        (name, base, name, base, str(spec["revision"])),
    ).fetchall()
    return {
        "accepted_base" if r["acceptance"] else "last_failed_on_base": r for r in rows
    }


def recent_measurements(db, name, spec, methods):
    """Latest advisory comparison per eligible method in this scope."""
    from .agenda import binding

    goal = binding(spec)
    if not methods or not goal:
        return {}
    rows = db.execute(
        """SELECT DISTINCT ON (m.method) m.method,m.implementation,m.result,n.status
           FROM arc_measurement m
           JOIN arc_node n ON n.campaign=m.campaign AND n.id=m.result AND n.operation=m.operation
           JOIN arc_work w ON w.campaign=m.campaign AND w.operation=m.operation
           WHERE m.campaign=%s AND m.approval=%s AND m.method=ANY(%s::bigint[])
             AND n.kind='measurement' AND n.author='evaluator' AND n.evidence IS NOT NULL
             AND n.status IN ('counterexample','no_counterexample')
             AND w.state='finished' AND w.spec#>>'{snapshot,base}'=%s
             AND w.spec#>>'{agenda,focus}'=%s AND EXISTS (
               SELECT FROM jsonb_array_elements(w.spec#>'{agenda,goals}') g
               WHERE g->>'id'=%s AND g->>'revision'=%s)
           ORDER BY m.method,m.result DESC""",
        (
            name,
            spec["revision"],
            methods,
            spec["snapshot"]["base"],
            str(goal[0]),
            str(goal[0]),
            str(goal[1]),
        ),
    ).fetchall()
    return {
        r["method"]: dict(
            implementation=r["implementation"], result=r["result"], status=r["status"]
        )
        for r in rows
    }


def catalog(db, name, policy, spec=None):
    methods = []
    if policy.get("evolution", {}).get("measurements"):
        for row in available(db, name, policy):
            meta = row["metadata"]
            check = meta.get("check", {})
            methods.append(
                dict(
                    id=row["id"],
                    family=meta["family"],
                    size=meta.get("size"),
                    max_cpu_ns=meta.get("max_cpu_ns"),
                    path=check.get("path"),
                    test=check.get("test"),
                )
            )
    if spec:
        history = recent_measurements(db, name, spec, [m["id"] for m in methods])
        for method in methods:
            if method["id"] in history:
                method["last_on_base"] = history[method["id"]]
    criteria = policy.get("criteria")
    if isinstance(criteria, dict) and "program" in criteria:
        criteria = {"program": {k: criteria["program"][k] for k in ("method", "paths")}}
    return dict(
        primary=bool(policy.get("evaluator")),
        criteria=criteria,
        validated=methods,
    )


def select(db, name, policy, method):
    if method == "primary":
        if not policy.get("evaluator"):
            raise ValueError("Missing primary evaluator")
        return "primary"
    if type(method) is not int or not policy.get("evolution", {}).get("measurements"):
        raise ValueError("Select a validated measurement")
    return str(recipe(db, name, policy, method)["id"])


def verify(db, name, op, item, nodes):
    """Bind a measured conclusion to a verified result. Findings remain exploratory."""
    measured = [n for n in nodes if n["kind"] in ("evaluation", "measurement")]
    match = item.get("assessment")
    if not match and not measured:
        return None
    if not match:
        raise ValueError("Explain how the evaluator measures this goal")
    spec = db.execute(
        "SELECT spec FROM arc_work WHERE campaign=%s AND operation=%s", (name, op)
    ).fetchone()["spec"]
    policy = spec["live"]
    method = match.get("method")
    if (match["source"] == "primary") == bool(method):
        raise ValueError("Only validated measurements take a method ID")
    selected = select(db, name, policy, method or "primary")
    if item["outcome"] in ("achieved", "disproved") and not measured:
        raise ValueError("Cite a result from the matched evaluator")
    for node in measured:
        prior = db.execute(
            "SELECT spec FROM arc_work WHERE campaign=%s AND operation=%s",
            (name, node["operation"]),
        ).fetchone()
        if (
            not prior
            or node["author"] != "evaluator"
            or not node["evidence"]
            or node["metadata"].get("stale")
            or prior["spec"]["revision"] != spec["revision"]
            or approval_digest(prior["spec"]["live"]) != approval_digest(policy)
        ):
            raise ValueError("Stale or incompatible evidence")
        if node["kind"] == "evaluation":
            if method or node["metadata"].get("evaluator") != policy["evaluator"]:
                raise ValueError("Unrelated primary evaluation")
        else:
            if item["outcome"] == "achieved" and node["status"] == "counterexample":
                raise ValueError("Resolve the counterexample first")
            if (
                not method
                or node["status"] == "inconclusive"
                or not db.execute(
                    """SELECT 1 FROM arc_measurement WHERE campaign=%s AND result=%s
                   AND operation=%s AND method=%s AND approval=%s""",
                    (name, node["id"], node["operation"], method, spec["revision"]),
                ).fetchone()
            ):
                raise ValueError("Incompatible measurement")
    return selected


def terms(text):
    """Canonicalise wording, preserving negation, numbers and repeated terms."""
    import re

    aliases = {
        "measuring": "measure",
        "measured": "measure",
        "testing": "test",
        "versus": "vs",
        "queries": "query",
        "benchmarks": "benchmark",
        "lookups": "lookup",
        "latencies": "latency",
    }
    words = [aliases.get(w, w) for w in re.findall(r"\w+", text.casefold())]
    content = [
        w
        for w in words
        if w
        not in {
            "a",
            "the",
            "an",
            "does",
            "can",
            "is",
            "are",
            "how",
            "what",
            "we",
            "to",
            "of",
            "for",
            "on",
            "test",
            "measure",
            "check",
            "compare",
            "evaluate",
            "benchmark",
        }
    ]
    return sorted(content) if content else words


def experiment(db, t, args):
    """Derive identity from locked turn inputs, never from the display title or novelty."""
    spec = t["spec"]
    details = args.get("experiment")
    if not details:
        if args.get("expected_output") == "experiment":
            raise ValueError("Supply experiment question, inputs, protocol and novelty")
        return None
    if args.get("replicates") and not args.get("reason"):
        raise ValueError("Explain why this experiment needs replicating")
    policy = spec["live"]
    method = details.get("method")
    if method:
        if not policy.get("evolution", {}).get("measurements"):
            raise ValueError("Advisory measurements unavailable")
        identity = recipe(db, t["campaign"], policy, method)
        version = [identity["digest"], identity["revision"]]
    else:
        version = "primary"
    inputs = details["inputs"].strip()
    question = terms(details["question"])
    protocol = terms(details["protocol"])
    if not question or not protocol:
        raise ValueError("Describe the experiment")
    return digest(
        encode(
            [
                spec["snapshot"]["base"],
                approval_digest(policy),
                version,
                question,
                inputs,
                protocol,
                sorted(args.get("targets", [])),
                sorted(args.get("environment_requirements", [])),
                args.get("lineage"),
                sorted(args.get("combine", [])),
                sorted(args.get("artifact_ids", [])),
            ]
        )
    )
