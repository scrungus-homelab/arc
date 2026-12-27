"""Derive operation inputs from locked campaign state and a trusted evaluator grant."""

import os
import re

from ..role_profiles import selection
from . import batches, checks, evolution, knowledge, resources
from .repository import EMPTY_BASE, _scope


POLICY_VERSION = 1
AGENTS = ("mastermind", "worker", "analist")


def validate_profiles(profiles):
    if not isinstance(profiles, dict) or set(profiles) != set(AGENTS):
        raise ValueError("Choose a model and reasoning level for each research agent.")
    for role, profile in profiles.items():
        if (
            not isinstance(profile, dict)
            or set(profile) != {"model", "effort"}
            or not profile["model"]
        ):
            raise ValueError("Invalid model or reasoning level for " + role)
        # The Analist has a separate research identity on the worker transport.
        selection("worker" if role == "analist" else role, **profile)


def profiles(policy):
    if "agent_models" in policy:
        return policy["agent_models"]
    return {
        role: dict(
            model=policy["model"],
            effort=(
                policy["effort"]
                if role == "mastermind"
                else policy.get("worker_effort", policy["effort"])
            ),
        )
        for role in AGENTS
    }


def grant_for(row):
    return row.get("evaluator_grant")


def generate(row):
    """Keep the research base, registered package and evaluator authority distinct."""
    cfg = row["config"]
    repo = row["repository"]
    project = row.get("github_project")
    grant = grant_for(row)
    pin = row["package"] or EMPTY_BASE
    if project:
        if (project["repository"].lower() != repo
                or not re.fullmatch(r"[1-9][0-9]{0,18}", project["id"])
                or not re.fullmatch(r"(?:[a-f0-9]{40})?", project["head"])
                or project["head"] != row["package"]):
            raise ValueError(
                "Refresh the GitHub connection and review the registered repository revision."
            )
    if not project and not grant:
        raise ValueError("Connect a repository before configuring this campaign.")
    result = dict(
        repository=repo, package=pin, base=pin, branch="arc/research",
        objective=cfg.get("objective"), model=cfg.get("model"), budget=row["budget"],
        paths=cfg.get("paths", ["**"]), transport="mounted-v1", evaluator=None,
        effort="medium", worker_effort="low", reserve=80000, timeout=300,
        resources=resources.reviewed({}),
    )
    if project:
        result["repository_id"] = project["id"]
    if grant is not None:
        if (grant["repository"] != repo or grant["package"] != pin
                or grant.get("repository_id") != result.get("repository_id")
                or not grant["evaluator"] or "checks" in cfg or "paths" in cfg):
            raise ValueError(
                "Ask the operator to register the evaluator for this repository and package revision."
            )
        for key in (
            "base",
            "evaluator",
            "paths",
            "criteria",
            "guidance",
            "effort",
            "worker_effort",
            "reserve",
            "timeout",
            "resources",
            "knowledge",
            "promotion_criteria",
            "evolution",
            "seed_batches",
            "workspace_seconds",
            "workspace_bytes",
        ):
            if key in grant:
                result[key] = grant[key]
    if "agent_models" in cfg:
        agents = cfg["agent_models"]
        validate_profiles(agents)
        if agents["mastermind"]["model"] != result["model"]:
            raise ValueError("Inconsistent Mastermind model")
        result.update(
            agent_models=agents,
            effort=agents["mastermind"]["effort"],
            worker_effort=agents["worker"]["effort"],
        )
    elif "effort" in cfg:
        result.update(effort=cfg["effort"], worker_effort=cfg["effort"])
    paths = result["paths"]
    if not isinstance(paths, list) or len(paths) > 64:
        raise ValueError("Choose up to 64 editable files or folders.")
    try:
        exact, prefixes = _scope(paths)
    except ValueError as exc:
        raise ValueError(
            "Fix editable paths in Configure. Use repository-relative files or folders."
        ) from exc
    if program := cfg.get("program"):
        if (
            grant
            or cfg.get("checks")
            or any(
                path not in exact and not path.startswith(prefixes)
                for path in program["paths"]
            )
        ):
            raise ValueError("Review the installed evaluator and its input paths.")
        result.update(
            criteria={"program": program}, evaluator=os.getenv("ARC_CHECKS_IMAGE")
        )
    if cfg.get("checks"):
        rules = checks.validate(cfg["checks"])
        if any(r["path"] not in exact and not r["path"].startswith(prefixes) for r in rules):
            raise ValueError("Include every evaluator file in the editable paths.")
        result.update(
            grading_checks=rules,
            criteria={"checks": rules},
            evaluator=os.getenv("ARC_CHECKS_IMAGE"),
        )
    # One effective policy for admission, approval, display and all new work.
    # Do not persist runtime availability or mutable slot occupancy in an approval.
    try:
        ceiling = resources.reviewed(result["resources"])
        result.update(
            resource_ceiling=ceiling,
            resources=resources.effective(ceiling, cfg.get("resources", {})),
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "Reduce evaluator limits in Configure to the reviewed resource ceiling."
        ) from exc
    result.update(
        policy_version=POLICY_VERSION,
        checks_image=os.getenv("ARC_CHECKS_IMAGE", ""),
        concurrency=cfg.get("concurrency", "auto"),
        agent_models=profiles(result),
    )
    try:
        batches.validate(result)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "Review seed batches. Use distinct seeds and a single GPU."
        ) from exc
    try:
        result = knowledge.standard(result)
        result["evolution"] = evolution.standard(result)
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise ValueError(
            "Review the evaluator grant’s measurement and methodology limits."
        ) from exc
    return result


def summary(row, policy=None):
    """Expose effective fields without disclosing the trusted grant."""
    policy = policy or generate(row)
    fields = (
        "policy_version",
        "concurrency",
        "base",
        "branch",
        "objective",
        "model",
        "budget",
        "paths",
        "evaluator",
        "repository",
        "package",
        "effort",
        "worker_effort",
        "timeout",
        "resources",
    )
    return dict(
        {k: policy[k] for k in fields},
        agent_models=profiles(policy),
        methodology_turns=min(policy["knowledge"]["methodology_turns"], 2**53 - 1),
        measurements=policy["evolution"]["measurements"],
        require_nomination=policy["evolution"]["nomination"],
    )
