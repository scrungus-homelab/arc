"""Expose only this controller's enrolled, available campaign bindings."""
import json
import os
import re


def available(rows, registered):
    try:
        mapping = json.loads(os.getenv("ARC_REPOSITORIES", "{}"))
    except ValueError:
        return []
    if not isinstance(mapping, dict):
        return []
    names = {r["name"] for r in rows}
    used = {r["repository"].lower() for r in rows if r.get("repository")}
    result = []
    for name, repo in sorted(mapping.items()):
        if (not re.fullmatch("[a-z][a-z0-9-]{0,62}", name)
                or not isinstance(repo, str)
                or not re.fullmatch("[a-z0-9_-]+/[a-z0-9_-][a-z0-9._-]*", repo)
                or name in names or repo in used or not registered(name, repo)):
            continue
        result.append({"name": name, "repository": repo})
    return result


def github_app():
    slug = os.getenv("ARC_GITHUB_APP_SLUG", "")
    return slug if re.fullmatch("[a-z0-9][a-z0-9-]{0,99}", slug) else None
