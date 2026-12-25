"""Trusted operator process only. No tenant RPC, webhook or raw ref parameters."""
import base64
import hashlib
import json
import re
import tempfile
import time
from dataclasses import dataclass
from uuid import UUID

from .github import Repository, operate
from .link import api


def github(method, path, token, body=None):
    return api(path, token=token, data=body, method=method)


def sign(app_id, pem):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    def encode(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=")

    now = int(time.time())
    claims = dict(iat=now - 60, exp=now + 240, iss=app_id)
    body = encode(b'{"alg":"RS256","typ":"JWT"}') + b"." + encode(json.dumps(claims).encode())
    key = serialization.load_pem_private_key(pem, None)
    signature = key.sign(body, padding.PKCS1v15(), hashes.SHA256())
    return (body + b"." + encode(signature)).decode()


def _pin(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{40}", value):
        raise ValueError("full approved revision required")
    return value


def create_personal_ref(app_id, jwt, source, binding, current, reserve, request=github):
    """Create once, never adopt, move or delete an existing ref.

    current reads an independent profile + verified identity snapshot immediately
    before the write. Record the exact main tip before attempting the POST.
    """
    uid = str(UUID(binding.uid))
    stack = "u" + hashlib.sha256(uid.encode()).hexdigest()[:19]
    if (binding.stack != stack or not binding.active or type(binding.github) is not int
            or binding.github <= 0 or binding.subject != uid or current() != binding):
        raise PermissionError("unverified source binding")
    ref = "refs/heads/users/" + stack

    def create(token, repo):
        if current() != binding or repo["owner"]["type"] != "Organization":
            raise PermissionError("source grant changed")
        root = "/repos/" + source.full_name
        tip = request("GET", root + "/git/ref/heads/main", token)
        if tip["ref"] != "refs/heads/main" or tip["object"]["type"] != "commit":
            raise ValueError("invalid main branch")
        release = _pin(tip["object"]["sha"])
        if current() != binding or not reserve(release):
            raise PermissionError("source grant changed or already claimed")
        result = request("POST", root + "/git/refs", token,
                         {"ref": ref, "sha": release})
        if result["ref"] != ref or result["object"]["sha"] != release:
            raise ValueError("unconfirmed branch")
        return ref

    return operate(request, jwt, app_id, source, "branch", create)


@dataclass(frozen=True)
class Approval:
    """From the trusted review ledger, never supplied by the personal controller."""
    uid: str
    target: Repository
    campaign: str
    operation: str
    stamp: str
    paths: tuple[str, ...]
    base: str
    commit: str
    main: str = ""
    integrate: bool = False


def publish_accepted(repo, approval, changes, current):
    """Rebuild the reviewed commit and compare it before the leased push."""
    from arc_lab.controller.repository import BRANCH, validate_changes

    _pin(approval.base)
    _pin(approval.commit)
    if current() != approval or approval.commit == approval.base:
        raise PermissionError("missing or stale approval")
    heads = repo.heads()
    head = heads.get(BRANCH)
    if approval.main and heads.get("refs/heads/main") != _pin(approval.main):
        raise ValueError("main changed")
    if head == approval.commit:
        return head
    if head != approval.base:
        raise ValueError("unexpected research branch tip")
    # Wildcard authorization still validates every changed path. The commit
    # builder independently checks the exact tree delta before publication.
    paths = sorted(changes) if tuple(approval.paths) == ("**",) else approval.paths
    view = repo.snapshot(head, paths)
    validate_changes(view["files"], changes, approval.paths)
    commit = repo.commit_changes(head, changes, approval.operation, approval.stamp,
                                 upstream=approval.main if approval.integrate else None)
    if approval.main and repo.heads() != heads:
        raise ValueError("repository changed during review")
    if commit != approval.commit or current() != approval:
        raise PermissionError("approved candidate changed")
    if repo.publish(head, commit) != commit:
        raise ValueError("unconfirmed publication")
    return commit


def publish_personal(app_id, jwt, approval, changes, current, request=github):
    """current verifies entitlement, link, exclusive campaign and approval."""
    from arc_lab.controller.repository import EMPTY_BASE, Repository as Checkout

    if current() != approval:
        raise PermissionError("missing grant")
    target = approval.target

    def publish(token, repo):
        if repo["owner"]["type"] != "User":
            raise PermissionError("personal product required")
        basic = base64.b64encode(("x-access-token:" + token).encode()).decode()
        with tempfile.TemporaryDirectory() as root:
            env = dict(PATH="/usr/bin:/bin", HOME=root, GIT_CONFIG_NOSYSTEM="1",
                       GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="https",
                       GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="http.followRedirects",
                       GIT_CONFIG_VALUE_0="false", GIT_CONFIG_KEY_1="http.extraHeader",
                       GIT_CONFIG_VALUE_1="Authorization: Basic " + basic)
            checkout = Checkout(root, "https://github.com/" + target.full_name + ".git", env,
                                empty_start=approval.main == EMPTY_BASE, personal_base=approval.base if approval.main else None)
            return publish_accepted(checkout, approval, changes, current)

    return operate(request, jwt, app_id, target, "branch", publish)
