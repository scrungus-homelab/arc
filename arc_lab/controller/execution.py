"""Derive personal execution settings from a campaign and its trusted evaluator grant."""

import json
import os
import re

from . import resources
from .repository import EMPTY_BASE, _scope


def installed(name):
    return json.loads(os.getenv("ARC_CAMPAIGNS", "{}")).get(name)


def automatic(row):
    if not row.get("github_project") or row.get("mode") != "subscription":
        return False
    grant = installed(row["name"])
    return grant is None or grant.get("automatic") is True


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
    return dict(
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
