"""Read-only projection for the final research prompt. Never used for authority."""

import re
from copy import deepcopy


def same_record(left, right):
    # Node IDs identify immutable text within this campaign. A mutable claim or
    # goal also needs its revision. Never match records by a shared text prefix.
    return (
        type(left.get("id")) is int
        and type(right.get("id")) is int
        and left["id"] == right["id"]
        and left.get("revision") == right.get("revision")
    )


def compact_history(context, nodes):
    """Keep node identifiers for scoped reads and group records from one job."""
    campaigns = {n.get("campaign") for n in nodes}
    if len(campaigns) == 1 and None not in campaigns and "campaign" not in context:
        context["campaign"] = campaigns.pop()
        for node in nodes:
            del node["campaign"]

    operations = {}
    for node in nodes:
        if type(node.get("id")) is not int:
            continue
        # Tools take node IDs. The complete digest remains retrievable via
        # research.get_evidence, including for records outside this page.
        evidence = node.get("evidence")
        if isinstance(evidence, str) and re.fullmatch("[0-9a-f]{64}", evidence):
            del node["evidence"]
            node["has_evidence"] = True
        elif node.get("evidence") is None:
            node.pop("evidence", None)
        if node.get("metadata") == {}:
            del node["metadata"]
        operation = node.get("operation")
        if operation is None:
            node.pop("operation", None)
        elif operation in operations:
            del node["operation"]
            node["same_operation_as"] = operations[operation]
        else:
            operations[operation] = node["id"]


def project(packet):
    """The caller has already removed workspace files and trusted instructions."""
    data = deepcopy(packet)
    context = data.get("context")
    if not isinstance(context, dict):
        return data

    objective = data.get("objective")
    if objective and context.get("objective") == objective:
        del context["objective"]
    goals = (data.get("agenda") or {}).get("goals", [])
    for goal in goals:
        for entry in context.get("frontier", []):
            if (
                goal.get("id") is not None
                and entry.get("goal") == goal["id"]
                and entry.get("goal_title") == goal.get("title")
            ):
                entry.pop("goal_title", None)
        # The agenda creates titles from either the mission or its first 300 characters.
        question = goal.get("question")
        if question and goal.get("title") in (question, question[:300]):
            del goal["title"]
        if objective and goal.get("question") == objective:
            del goal["question"]
            goal["question_ref"] = "objective"

    checks = data.get("grading_checks")
    criteria = (data.get("evaluators") or {}).get("criteria")
    if checks and isinstance(criteria, dict) and criteria.get("checks") == checks:
        del criteria["checks"]
        criteria["checks_ref"] = "grading_checks"

    plan = data.get("plan") or {}
    if plan.get("body") and plan.get("reason") in (plan["body"], plan["body"][:4000]):
        del plan["reason"]
    meta = plan.get("metadata", {})
    if data.get("paths") and meta.get("targets") == data["paths"]:
        del meta["targets"]
        meta["targets_ref"] = "paths"

    # Retain digest membership and outcome links. Collapse only if every
    # displayed field can be recovered from the same visible source.
    nodes = context.get("nodes", [])
    sources = list(context.get("consolidated", []))
    sources.extend(
        entry["outcome"]
        for entry in context.get("frontier", [])
        if entry.get("outcome")
    )
    for source in sources:
        if any(
            same_record(source, node) and source.items() <= node.items()
            for node in nodes
        ):
            for key in ("title", "kind", "confidence", "status"):
                source.pop(key, None)

    # A frontier revision describes scheduling state, not a revision of
    # the immutable investigation text. Keep status, priority and revision.
    for entry in context.get("frontier", []):
        if (
            plan.get("id") == entry.get("id")
            and plan.get("id")
            and plan.get("title")
            and entry.get("title") == plan.get("title")
        ):
            entry.pop("title", None)
            entry["title_ref"] = "plan.title"

    for node in nodes:
        if node.get("kind") == "investigation" and same_record(node, plan):
            if plan.get("body") and node.get("body") == plan["body"][:1200]:
                del node["body"]
                node["body_ref"] = "plan.body"
            if plan.get("title") and node.get("title") == plan["title"]:
                del node["title"]
                node["title_ref"] = "plan.title"
        # The graph may already have clipped an excerpt at this boundary.
        if len(node.get("body", "")) == 1200:
            node["possibly_truncated"] = True

    compact_history(context, nodes)

    # The focus and recent pages can contain the very same edge.
    if "edges" in context:
        unique = {}
        for edge in context["edges"]:
            unique.setdefault(tuple(sorted(edge.items())), edge)
        context["edges"] = list(unique.values())
    return data
