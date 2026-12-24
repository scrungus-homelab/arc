"""GitHub checks for trusted management only. Never run in a tenant stack."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Repository:
    owner: int
    installation: int
    repository: int
    full_name: str

    def __post_init__(self):
        if any(type(v) is not int or v <= 0
               for v in (self.owner, self.installation, self.repository)):
            raise ValueError("invalid GitHub ID")
        if not re.fullmatch(r"[A-Za-z0-9-]+/(?![.]{1,2}$)[A-Za-z0-9_.-]+", self.full_name):
            raise ValueError("invalid repository")


def personal_repository(binding, installation, repository, app_id):
    """Require an independently verified link and live GitHub responses."""
    uid = binding.github
    if (not binding.active or type(uid) is not int or uid <= 0
            or installation["account"]["type"] != "User"
            or repository["owner"]["type"] != "User"
            or repository["owner"]["id"] != uid
            or installation["account"]["id"] != uid
            or repository["archived"] or repository["disabled"]):
        raise PermissionError("personal repository unavailable")
    target = Repository(uid, installation["id"], repository["id"], repository["full_name"])
    check_installation(target, installation, app_id)
    return target


def check_installation(target, info, app_id):
    if (info["app_id"] != app_id or info["id"] != target.installation
            or info["account"]["id"] != target.owner
            or info["account"]["login"].lower() != target.full_name.split("/")[0].lower()
            or not (info["repository_selection"] == "selected" or
                    (info["repository_selection"] == "all" and info["account"].get("type") == "User"))
            or info["suspended_at"] is not None):
        raise PermissionError("installation mismatch")


def operate(api, jwt, app_id, target, purpose, operation):
    """Internal dispatcher. The caller rechecks the grant before each operation.

    Only management code supplies operation. Never send a bearer to ARC clients.
    """
    permissions = {
        "inspect": {"metadata": "read"},
        "read": {"contents": "read"},
        "branch": {"contents": "write"},
        "draft": {"contents": "read", "pull_requests": "write"},
    }[purpose]
    path = f"/app/installations/{target.installation}"
    check_installation(target, api("GET", path, jwt), app_id)
    response = api("POST", path + "/access_tokens", jwt,
                   {"repository_ids": [target.repository], "permissions": permissions})
    token = response["token"]
    try:
        if response["permissions"] not in (permissions, dict(permissions, metadata="read")):
            raise PermissionError("unexpected permissions")
        listing = api("GET", "/installation/repositories", token)
        if listing["total_count"] != 1 or len(listing["repositories"]) != 1:
            raise PermissionError("unexpected repository scope")
        repo = listing["repositories"][0]
        if (repo["id"] != target.repository or repo["owner"]["id"] != target.owner
                or repo["full_name"] != target.full_name or repo["archived"] or repo["disabled"]):
            raise PermissionError("repository changed")
        return operation(token, repo)
    finally:
        api("DELETE", "/installation/token", token)
