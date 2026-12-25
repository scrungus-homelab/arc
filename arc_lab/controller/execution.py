"""Derive operation inputs from locked campaign state and a trusted evaluator grant."""

import os
import re

from . import checks, resources
from .repository import EMPTY_BASE, _scope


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
            raise ValueError("campaign repository binding changed")
    if not project and not grant:
        raise ValueError("missing repository binding")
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
            raise ValueError("evaluator binding changed")
        for key in ("base", "evaluator", "paths", "criteria", "guidance", "effort",
                    "worker_effort", "reserve", "timeout", "resources", "knowledge",
                    "promotion_criteria", "evolution", "seed_batches", "overlap_evaluation", "workspace_seconds",
                    "workspace_bytes"):
            if key in grant:
                result[key] = grant[key]
    paths = result["paths"]
    if not isinstance(paths, list) or len(paths) > 64:
        raise ValueError("Choose up to 64 editable files or folders.")
    exact, prefixes = _scope(paths)
    if cfg.get("checks"):
        rules = checks.validate(cfg["checks"])
        if any(r["path"] not in exact and not r["path"].startswith(prefixes) for r in rules):
            raise ValueError("Include every evaluator file in the editable paths.")
        result.update(grading_checks=rules, criteria={"checks": rules}, evaluator=os.environ["ARC_CHECKS_IMAGE"])
    return result


def summary(row):
    """Expose editable fields without disclosing the trusted grant."""
    policy = generate(row)
    return {k: policy[k] for k in ("base", "branch", "objective", "model", "budget",
                                    "paths", "evaluator", "repository", "package", "effort",
                                    "worker_effort", "timeout", "resources")}
