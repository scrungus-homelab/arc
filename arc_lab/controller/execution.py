"""Derive personal execution settings from a campaign and its trusted evaluator grant."""

import json
import os
import re

from . import checks, resources
from .repository import EMPTY_BASE, _scope


def installed(name):
    return json.loads(os.getenv("ARC_CAMPAIGNS", "{}")).get(name)


def automatic(row):
    if not row.get("github_project") or row.get("mode") != "subscription":
        return False
    grant = installed(row["name"])
    return grant is None or grant.get("automatic") is True


def portable(row):
    return bool(
        os.getenv("ARC_CHECKS_IMAGE")
        and automatic(row)
        and installed(row["name"]) is None
    )


def minimum(policy):
    # Subscription usage arrives after a turn. Keep room for both roles.
    return 32000 if policy.get("portable") else 2 * policy["reserve"]


def generate(row):
    """Always recompute from the locked row. Never accept policy fields from a client."""
    if not automatic(row):
        raise ValueError("expected a personal GitHub campaign")
    project = row["github_project"]
    repo = row["repository"]
    head = project["head"]
    if (
        project["repository"].lower() != repo
        or not re.fullmatch(r"[1-9][0-9]{0,18}", project["id"])
        or not re.fullmatch(r"(?:[a-f0-9]{40})?", head)
        or row["package"] != head
    ):
        raise ValueError("campaign repository binding changed")
    cfg = row["config"]
    grant = installed(row["name"])
    paths = ["**"]
    evaluator = None
    if grant is not None:
        if (
            os.getenv("ARC_PERSONAL_DISPATCH") != "1"
            or grant.get("transport") != "mounted-v1"
            or grant.get("repository") != repo
            or grant.get("id") != project["id"]
        ):
            raise ValueError("evaluator binding changed")
        evaluator = grant["evaluator"]
        paths = grant["paths"]
        _scope(paths)
    extra = {}
    if portable(row):
        extra["portable"] = True
        paths = cfg.get("paths", paths)
        if not isinstance(paths, list) or len(paths) > 64:
            raise ValueError("Choose up to 64 editable files or folders.")
        exact, prefixes = _scope(paths)
        if cfg.get("checks"):
            extra["criteria"] = {"checks": checks.validate(cfg["checks"])}
            if any(
                rule["path"] not in exact and not rule["path"].startswith(prefixes)
                for rule in cfg["checks"]
            ):
                raise ValueError("Include every evaluator file in the editable paths.")
            evaluator = os.environ["ARC_CHECKS_IMAGE"]
    return dict(
        **extra,
        automatic=True,
        repository=repo,
        repository_id=project["id"],
        package=head or EMPTY_BASE,
        base=head or EMPTY_BASE,
        branch="arc/research",
        objective=cfg["objective"],
        model=cfg["model"],
        budget=row["budget"],
        paths=paths,
        transport="mounted-v1",
        evaluator=evaluator,
        effort="medium",
        worker_effort="low",
        reserve=80000,
        timeout=300,
        resources=resources.reviewed({}),
    )
