"""Opt-in adaptive CPU measurements. Mutations run under the campaign lock."""

from psycopg.types.json import Jsonb

from .storage import approval_digest
from . import graph
from .mcp import registry
from .repository import validate_changes
from .storage import digest, encode, store
from .workspace import require

FAMILY = "lookup.workload.v1"


def validate(policy):
    if "evolution" not in policy:
        return
    limits = policy["evolution"]
    require(
        isinstance(limits, dict)
        and set(limits) == {"family", "measurements", "methodology_turns", "nomination"}
    )
    require(limits["family"] == FAMILY and type(limits["nomination"]) is bool)
    for k in ("measurements", "methodology_turns"):
        require(type(limits[k]) is int and 0 <= limits[k] <= 2**53 - 1)
    require(
        policy.get("transport") == "mounted-v1"
        and policy["paths"] == ["lookup.txt"]
        and not policy.get("resources", {}).get("gpu_count")
        and not policy.get("overlap_evaluation")
        and "seed_batches" not in policy
        and policy.get("criteria", {}) == {}
    )


def current(c, spec):
    from .repository import EMPTY_BASE
    policy = spec["live"]
    if "resumed_plan" in spec:
        # saved_plan.resume binds the original policy and narrows this worker's reserve.
        original = spec["resumed_plan"]["original_reserve"]
        if not 0 < policy["reserve"] <= original:
            return False
        policy = dict(policy, reserve=original)
    return (
        c["desired"] == "running"
        and not c["blockers"]
        and c["unknowns"] == c["waived_unknowns"]
        and c["approved"] == spec["revision"]
        and (c["package"] == policy["package"] or
             (c["package"] == "" and policy["package"] == EMPTY_BASE))
        and c["approval_binding"] == approval_digest(policy)
    )


def retained(db, campaign, spec, key):
    node = graph.lookup(db, campaign, key)
    require(node["kind"] == "implementation" and node["author"] == "worker")
    source = db.execute(
        """SELECT w.spec FROM arc_work w JOIN arc_turn t USING(operation)
           WHERE w.operation=%s AND w.campaign=%s AND w.state='finished'
           AND t.role='worker' AND t.state='finished'""",
        (node["operation"], campaign),
    ).fetchone()
    require(source and source["spec"].get("implementation") == key)
    prior = source["spec"]
    snap = spec["snapshot"]
    require(
        not prior.get("integration")
        and prior["live"]["package"] == spec["live"]["package"]
        and prior["snapshot"]["files"] == snap["files"]
    )
    record = graph.artifact(db, campaign, key)
    require(record["base"] == snap["base"] == prior["snapshot"]["base"])
    validate_changes(snap["files"], record["changes"], spec["live"]["paths"])
    return node, record


def stage(db, t, name, args):
    spec = t["spec"]
    c = t["campaign"]
    limits = spec["live"].get("evolution") or spec["live"]["knowledge"]
    if name in ("measurements.propose", "evaluations.request_final"):
        require(not spec.get("integration"))
        _, record = retained(db, c, spec, args["implementation"])
        if name == "measurements.propose":
            require(t["investigation"] == spec["plan"]["id"] and limits["measurements"])
            require(
                spec["snapshot"]["files"] == {"lookup.txt": "linear\n"}
                and record["changes"].get("lookup.txt")
                in ("sorted-only\n", "indexed\n")
            )
        else:
            require(limits["nomination"] and not spec["snapshot"].get("pending"))
        require(
            not db.execute(
                """SELECT 1 FROM arc_mcp_write WHERE attempt=%s AND pending->>'tool'=%s""",
                (t["attempt"], name),
            ).fetchone()
        )
    elif name == "methodology.commission":
        require(limits["methodology_turns"] > 0)
        graph.lookup(db, c, args["target"])
    elif name == "evaluators.flag":
        require(graph.lookup(db, c, args["evaluator"])["kind"] == "evaluator_version")
    elif name == "evaluators.propose":
        require(graph.lookup(db, c, args["measurement"])["kind"] == "measurement")
    else:
        require(name == "evaluators.vote")
        # Attempt-level deduplication alone cannot prevent conflicting votes
        # under two different request IDs in the same turn.
        require(
            not db.execute(
                """SELECT 1 FROM arc_mcp_write WHERE attempt=%s AND
            pending->>'tool'=%s AND CAST(pending->'args'->>'proposal_id' AS bigint)=%s""",
                (t["attempt"], name, args["proposal_id"]),
            ).fetchone()
        )
        require(graph.lookup(db, c, args["proposal_id"])["kind"] == "method_proposal")
    return dict(status="pending settlement"), dict(
        kind="adaptive", tool=name, args=args
    )


def commission(db, w, purpose, target, title, body):
    spec, c = w["spec"], w["campaign"]
    used = db.execute(
        """SELECT count(*) AS n FROM arc_method_task
                         WHERE campaign=%s AND approval=%s""",
        (c, spec["revision"]),
    ).fetchone()["n"]
    if (
        used
        >= (spec["live"].get("evolution") or spec["live"]["knowledge"])[
            "methodology_turns"
        ]
    ):
        return False
    author = "analist" if purpose == "replication" else "controller"
    task = graph.add(
        db,
        c,
        dict(
            kind="investigation",
            title=title,
            body=body,
            links=[dict(target=target, relation="investigates")],
        ),
        author,
        w["operation"],
    )
    # Never relabel an existing investigation as an authorised analist turn.
    n = graph.lookup(db, c, task)
    if n["operation"] != w["operation"] or n["author"] != author:
        return False
    return bool(
        db.execute(
            """INSERT INTO arc_method_task VALUES (%s,%s,%s,%s)
        ON CONFLICT DO NOTHING RETURNING investigation""",
            (c, task, spec["revision"], purpose),
        ).fetchone()
    )


def reserve(db, w, item, report):
    spec, c, op = w["spec"], w["campaign"], w["operation"]
    p = spec["live"]
    require(not spec.get("implementation") and not spec.get("integration"))
    require(spec["snapshot"]["files"] == {"lookup.txt": "linear\n"})
    node, record = retained(db, c, spec, item["implementation"])
    require(record["changes"]["lookup.txt"] in ("indexed\n", "sorted-only\n"))
    plan = spec["plan"]["id"]
    used = db.execute(
        """SELECT count(*) AS n FROM arc_measurement
        WHERE campaign=%s AND approval=%s""",
        (c, spec["revision"]),
    ).fetchone()["n"]
    require(used < p["evolution"]["measurements"])
    recipe = dict(
        family=FAMILY,
        size=item["size"],
        package=p["package"],
        runner=p["evaluator"],
        objective=p["objective"],
        policy=approval_digest(p),
        revision=1,
    )
    key = digest(encode(recipe))
    method = db.execute(
        "SELECT id,tier FROM arc_method WHERE campaign=%s AND digest=%s", (c, key)
    ).fetchone()
    if method:
        require(method["tier"] != "suspended")
        version = method["id"]
    else:
        version = graph.node(
            db,
            c,
            "evaluator_version",
            "Shuffled lookup",
            f"Size {item['size']}, recipe {key}",
            operation=op,
            author="controller",
            metadata=recipe,
        )
        db.execute(
            "INSERT INTO arc_method(campaign,id,digest) VALUES (%s,%s,%s)",
            (c, version, key),
        )
    proposal = graph.node(
        db,
        c,
        "measurement_request",
        item["hypothesis"],
        item["falsifier"],
        operation=op,
        author="controller",
    )
    for target, relation in [
        (version, "uses"),
        (report, "derived_from"),
        (node["id"], "tests"),
    ]:
        graph.edge(db, c, proposal, target, relation)
    require(
        db.execute(
            """INSERT INTO arc_measurement(operation,campaign,approval,investigation,method,implementation,proposal)
        VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING operation""",
            (op, c, spec["revision"], plan, version, node["id"], proposal),
        ).fetchone()
    )
    return dict(
        measurement=dict(
            family=FAMILY, size=item["size"], implementation_digest=node["evidence"]
        ),
        subject=node["id"],
    )


def check_evidence(e, size):
    fields = {
        "baseline_errors",
        "candidate_errors",
        "ordered_errors",
        "good_errors",
        "broken_errors",
        "holdout_good",
        "holdout_broken",
        "replay_errors",
    }
    require(isinstance(e, dict) and set(e) == fields | {"samples", "cpu_ns", "seed"})
    require(
        all(type(x) is int for x in e.values())
        and e["samples"] == size + 2
        and 0 <= e["seed"] < 2**63
        and 0 <= e["cpu_ns"] < 2**63
        and all(0 <= e[k] <= size + 2 for k in fields)
    )
    return (
        e["baseline_errors"] == e["good_errors"] == e["holdout_good"] == 0
        and min(e["broken_errors"], e["holdout_broken"]) > 0
        and e["candidate_errors"] == e["replay_errors"]
    )


def collect(db, w, uid, result):
    spec, c, op = w["spec"], w["campaign"], w["operation"]
    require(result["verdict"] == "measured")
    m = db.execute(
        "SELECT * FROM arc_measurement WHERE operation=%s AND campaign=%s FOR UPDATE",
        (op, c),
    ).fetchone()
    require(
        m and m["implementation"] == spec["subject"] and m["job_uid"] in (None, uid)
    )
    if m["result"]:
        require(graph.artifact(db, c, m["result"]) == result)
        return m["result"]
    e = result["evidence"]
    valid = check_evidence(e, spec["measurement"]["size"])
    if not valid:
        db.execute(
            """UPDATE arc_method SET tier='suspended', revision=revision+1
                      WHERE campaign=%s AND id=%s""",
            (c, m["method"]),
        )
    status = (
        "inconclusive"
        if not valid
        else "counterexample"
        if e["candidate_errors"]
        else "no_counterexample"
    )
    summary = (
        f"Shuffled errors {e['candidate_errors']} of {e['samples']}, "
        f"ordered errors {e['ordered_errors']}. Controls valid: {valid}."
    )
    key = graph.node(
        db,
        c,
        "measurement",
        "Lookup diagnostic: " + status,
        summary,
        author="evaluator",
        confidence="measured",
        operation=op,
        status=status,
        evidence=store(db, encode(result)),
    )
    for field, relation in [
        ("method", "uses"),
        ("proposal", "derived_from"),
        ("implementation", "tests"),
    ]:
        graph.edge(db, c, key, m[field], relation)
    db.execute(
        "UPDATE arc_measurement SET result=%s,job_uid=%s WHERE operation=%s",
        (key, uid, op),
    )
    if "knowledge" in w["spec"]["live"]:
        from . import knowledge

        knowledge.observe(
            db,
            w,
            key,
            [("input_order", "ordered and shuffled"), ("diagnostic", status)],
        )
    if not valid:
        event = graph.node(
            db,
            c,
            "method_decision",
            "Evaluator suspended",
            "Control or replay failed. Review earlier conclusions for this version.",
            author="controller",
            operation=op,
            status="suspended",
        )
        graph.edge(db, c, event, m["method"], "reviews")
        graph.edge(db, c, event, key, "derived_from")
    if status != "no_counterexample":
        if not commission(db, w, "analist", key, f"Review measurement {key}", summary):
            ref = graph.node(
                db,
                c,
                "finding",
                "Pending methodology review",
                summary,
                author="controller",
                operation=op,
                status="pending",
            )
            graph.edge(db, c, ref, key, "reviews")
    return key


def inspect(db, c, args):
    key = args["evaluator"]
    method = db.execute(
        """SELECT m.id,m.digest,m.revision,m.tier,n.metadata
        FROM arc_method m JOIN arc_node n USING(campaign,id)
        WHERE m.campaign=%s AND m.id=%s""",
        (c, key),
    ).fetchone()
    require(method)
    rows = db.execute(
        """SELECT d.*,n.body FROM arc_method_decision d JOIN arc_node n USING(campaign,id)
        WHERE d.campaign=%s AND d.method=%s AND d.id<%s ORDER BY d.id DESC LIMIT 5""",
        (c, key, args.get("before", 2**63 - 1)),
    ).fetchall()
    for p in rows[:4]:
        p["votes"] = db.execute(
            """SELECT voter,decision,reason,report FROM arc_method_vote
            WHERE campaign=%s AND proposal=%s ORDER BY voter""",
            (c, p["id"]),
        ).fetchall()
    return dict(
        method=method,
        proposals=rows[:4],
        next_before=rows[3]["id"] if len(rows) > 4 else None,
    )


def decision_binding(spec):
    return digest(encode([spec["revision"], spec["live"]]))


def propose(db, w, a):
    c, op = w["campaign"], w["operation"]
    row = db.execute(
        """SELECT m.method,v.revision,v.tier,v.digest,w.spec
        FROM arc_measurement m JOIN arc_method v ON v.campaign=m.campaign AND v.id=m.method
        JOIN arc_work w ON w.operation=m.operation
        WHERE m.campaign=%s AND m.result=%s AND w.state='finished'""",
        (c, a["measurement"]),
    ).fetchone()
    require(row and row["spec"]["live"] == w["spec"]["live"])
    require(
        not db.execute(
            """SELECT 1 FROM arc_method_decision
        WHERE campaign=%s AND method=%s AND revision=%s AND status='pending'
          AND binding=%s""",
            (c, row["method"], row["revision"], decision_binding(w["spec"])),
        ).fetchone()
    )
    if a["action"] == "promote":
        require(row["spec"]["revision"] == w["spec"]["revision"])
        require(
            not db.execute(
                """SELECT 1 FROM arc_method_decision
            WHERE campaign=%s AND method=%s AND id>%s""",
                (c, row["method"], a["measurement"]),
            ).fetchone()
        )
        require(graph.lookup(db, c, a["measurement"])["status"] != "inconclusive")
        require(row["tier"] == "experimental")
    else:
        require(row["tier"] in ("validated", "suspended"))
    binding = decision_binding(w["spec"])
    key = graph.node(
        db,
        c,
        "method_proposal",
        a["action"] + " evaluator " + str(row["method"]),
        f"{a['reason']} Recipe {row['digest']}, revision {row['revision']}, measurement {a['measurement']}, policy {binding}.",
        author="analist",
        operation=op,
    )
    graph.edge(db, c, key, row["method"], "reviews")
    graph.edge(db, c, key, a["measurement"], "derived_from")
    db.execute(
        """INSERT INTO arc_method_decision(campaign,id,method,revision,action,binding,measurement)
        VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (
            c,
            key,
            row["method"],
            row["revision"],
            a["action"],
            binding,
            a["measurement"],
        ),
    )


def qualified(db, c, proposal):
    result = graph.artifact(db, c, proposal["measurement"])
    method = graph.lookup(db, c, proposal["method"])["metadata"]
    require(digest(encode(method)) == proposal["recipe_digest"])
    return (
        result["verdict"] == "measured"
        and check_evidence(result["evidence"], method["size"])
        and 0 < result["evidence"]["cpu_ns"] <= 1_000_000_000
    )


def consensus(votes):
    if "reject" in votes.values():
        return "disputed"
    return (
        "applied"
        if votes == {"analist": "approve", "mastermind": "approve"}
        else "pending"
    )


def vote(db, w, a, voter, report):
    c, op, key = w["campaign"], w["operation"], a["proposal_id"]
    p = db.execute(
        """SELECT d.*,m.revision AS actual,m.digest AS recipe_digest FROM arc_method_decision d
        JOIN arc_method m ON m.id=d.method AND m.campaign=d.campaign
        WHERE d.campaign=%s AND d.id=%s FOR UPDATE""",
        (c, key),
    ).fetchone()
    require(
        p
        and p["status"] in ("pending", "disputed")
        and p["binding"] == decision_binding(w["spec"])
    )
    require(
        db.execute(
            """INSERT INTO arc_method_vote VALUES (%s,%s,%s,%s,%s,%s)
        ON CONFLICT DO NOTHING RETURNING voter""",
            (c, key, report, voter, a["decision"], a["reason"]),
        ).fetchone()
    )
    votes = {
        v["voter"]: v["decision"]
        for v in db.execute(
            "SELECT voter,decision FROM arc_method_vote WHERE campaign=%s AND proposal=%s",
            (c, key),
        )
    }
    status = consensus(votes)
    if p["actual"] != p["revision"]:
        status = "stale"
    elif status == "applied":
        promote = p["action"] == "promote"
        if promote and not qualified(db, c, p):
            status = "stale"
        else:
            db.execute(
                """UPDATE arc_method SET tier=%s,revision=revision+1
                          WHERE campaign=%s AND id=%s""",
                ("validated" if promote else "experimental", c, p["method"]),
            )
    db.execute("UPDATE arc_method_decision SET status=%s WHERE id=%s", (status, key))
    event = graph.node(
        db,
        c,
        "method_decision",
        f"{p['action']} evaluator {p['method']}: {status}",
        f"{voter} {a['decision']}: {a['reason']}",
        author="controller",
        operation=op,
        status=status,
    )
    graph.edge(db, c, event, key, "decides")
    graph.edge(db, c, event, report, "derived_from")
    graph.edge(db, c, event, p["method"], "reviews")


def apply(db, w, item, role, report):
    spec, c, op = w["spec"], w["campaign"], w["operation"]
    tool, a = item["tool"], item["args"]
    profile = registry.profile(role, spec)
    registry.check(profile, tool, dict(a, request_id="settlement"))
    author = "analist" if profile in ("analist", *registry.KNOWLEDGE_ANALISTS) else role
    if tool == "measurements.propose":
        return reserve(db, w, a, report)
    if tool == "evaluations.request_final":
        require(
            spec["live"]["evolution"]["nomination"]
            and not spec["snapshot"].get("pending")
        )
        node, _ = retained(db, c, spec, a["implementation"])
        require(
            not db.execute(
                """SELECT 1 FROM arc_node WHERE operation=%s
            AND (kind='conclusion' OR metadata ? 'upstream_action')""",
                (op,),
            ).fetchone()
        )
        graph.edge(db, c, report, node["id"], "nominates")
        return dict(
            nomination=str(node["operation"]),
            implementation=node["id"],
            plan=dict(
                id=report, title="Final evaluation", body=a["reason"], metadata={}
            ),
        )
    if tool == "methodology.commission":
        require(
            commission(
                db,
                w,
                "replication" if author == "analist" else "analist",
                a["target"],
                a["title"],
                a["body"],
            )
        )
    elif tool == "evaluators.flag":
        key = graph.node(
            db,
            c,
            "finding",
            "Evaluator review requested",
            a["reason"],
            author=author,
            operation=op,
        )
        graph.edge(db, c, key, a["evaluator"], "challenges")
        if author == "mastermind":
            commission(
                db, w, "analist", key, f"Review evaluator {a['evaluator']}", a["reason"]
            )
    elif tool == "evaluators.propose":
        propose(db, w, a)
    elif tool == "evaluators.vote":
        vote(db, w, a, author, report)
    return {}


def settle(db, w, c, role, report):
    spec = w["spec"]
    if not {"knowledge", "evolution"} & spec["live"].keys():
        return
    require(current(c, spec))
    if role == "worker" and spec.get("integration"):
        return
    for item in graph.pending(db, w["operation"], role):
        if item.get("kind") != "adaptive":
            continue
        try:
            with db.transaction():
                update = apply(db, w, item, role, report)
                if update:
                    db.execute(
                        "UPDATE arc_work SET spec=spec||%s WHERE operation=%s",
                        (Jsonb(update), w["operation"]),
                    )
            spec.update(update)
        except (KeyError, ValueError, TypeError):
            graph.node(
                db,
                c["name"],
                "diagnostic",
                "Adaptive request declined",
                item["tool"] + " failed settlement checks. No new work reserved.",
                author="controller",
                operation=w["operation"],
            )
