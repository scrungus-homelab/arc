"""Operator-only draft publication. No scheduler or web request can invoke this."""

import base64
import subprocess
import time
import http.client
import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode

from .. import promotion
from . import enrollment
from .storage import audit, encode


def api(token, path, data=None):
    conn = http.client.HTTPSConnection("api.github.com", timeout=30)
    try:
        conn.request(
            "POST" if data else "GET",
            path,
            body=encode(data) if data else None,
            headers={
                "Authorization": "Bearer " + token,
                "User-Agent": "arc-controller",
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        if response.status != (201 if data else 200):
            raise ValueError("GitHub proposal response requires reconciliation")
        return json.loads(response.read(2 << 20))
    finally:
        conn.close()


def app_token(root, repository):
    """Request a short-lived installation token for this product only."""

    def segment(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=")

    app_id = int((root / "app-id").read_text().strip())
    now = int(time.time())
    claims = dict(iat=now - 60, exp=now + 480, iss=str(app_id))
    payload = (
        segment(encode(dict(alg="RS256", typ="JWT"))) + b"." + segment(encode(claims))
    )
    signature = subprocess.run(
        ["/usr/bin/openssl", "dgst", "-sha256", "-sign", str(root / "app.pem")],
        input=payload,
        capture_output=True,
        check=True,
        timeout=5,
    ).stdout
    jwt = (payload + b"." + segment(signature)).decode()
    owner, repo = repository.split("/")
    installation = api(jwt, "/repos/" + repository + "/installation")
    if (
        installation["app_id"] != app_id
        or installation["account"]["login"] != owner
        or installation["repository_selection"] != "selected"
        or installation.get("suspended_at")
        or type(installation["id"]) is not int
    ):
        raise ValueError("expected a scoped GitHub App installation")
    # Private snapshot refs require read access even when listing PRs works.
    requested = dict(pull_requests="write")
    if installation.get("permissions", {}).get("contents") == "read":
        requested["contents"] = "read"
    result = api(
        jwt,
        f"/app/installations/{installation['id']}/access_tokens",
        dict(repositories=[repo], permissions=requested),
    )
    permissions = result["permissions"]
    if (
        [r["full_name"] for r in result["repositories"]] != [repository]
        or permissions not in (requested, dict(requested, metadata="read"))
    ):
        raise ValueError("unexpected installation token scope")
    return result["token"]


class Pulls:
    def __init__(self, name, repository):
        self.repo = repository
        from .repository import app_connection, app_transport
        self.bridge = None
        if app_transport():
            if os.getenv("ARC_GIT_STACK") != "owner":
                raise ValueError("personal proposals require management publication")
            self.bridge = app_connection(name,repository)
            return
        root = Path("/proposal-keys") / name
        if (root / "app-id").is_file():
            self.token = app_token(root, repository)
        else:
            self.token = (root / "token").read_text().strip()
        if (
            not self.token
            or not self.token.isascii()
            or not self.token.isprintable()
            or " " in self.token
        ):
            raise ValueError("missing proposal credential")

    def call(self, query="", data=None):
        if self.bridge:
            import ssl
            from urllib.parse import urlsplit
            url,auth=self.bridge
            target=urlsplit(url)
            ctx=ssl.create_default_context(cadata=base64.b64decode(os.environ["ARC_GIT_CA"]).decode())
            conn=http.client.HTTPSConnection(target.hostname,target.port,timeout=40,context=ctx)
            try:
                conn.request("POST",target.path+"/draft",body=encode(dict(query=query,data=data)),
                             headers={"Authorization":auth,"Content-Type":"application/json"})
                response=conn.getresponse()
                if response.status!=200:
                    raise ValueError("check GitHub before retrying draft")
                return json.loads(response.read(2<<20))
            finally:
                conn.close()
        return api(self.token, "/repos/" + self.repo + "/pulls" + query, data)


def verify_pr(pr, check, body):
    repo = check["repository"]
    number = pr["number"]
    if (
        type(number) is not int
        or number < 1
        or pr["head"]["repo"]["full_name"] != repo
        or pr["base"]["repo"]["full_name"] != repo
        or pr["head"]["sha"] != check["research"]
        or pr["head"]["ref"] != promotion.branch(check["research"])
        or pr["base"]["sha"] != check["main"]
        or pr["base"]["ref"] != "main"
        or pr["state"] != "open"
        or pr["draft"] is not True
        or (pr["body"] or "").replace("\r\n", "\n") != body
    ):
        raise ValueError("review remote proposal manually")
    return f"https://github.com/{repo}/pull/{number}"


def checked(db, args):
    owner = db.execute(
        "SELECT revision FROM arc_campaign WHERE name=%s FOR UPDATE", (args.name,)
    ).fetchone()
    if not owner or owner["revision"] != args.revision:
        raise ValueError("stale campaign revision")
    check = enrollment.promotion_check(db, args.name)
    if (
        check["stage"] != "review_required"
        or check["benchmark_receipt"] != args.receipt
    ):
        raise ValueError("current benchmark required")
    return check


def publish(db, args):
    origin = os.environ["ARC_ORIGIN"]
    if (
        not re.fullmatch(r"https://[A-Za-z0-9.-]+(:[0-9]+)?", origin)
        or not 1 <= len(args.reason.strip()) <= 500
    ):
        raise ValueError("review origin and reason")
    with db.transaction():
        check = checked(db, args)
        repo, main, tip = (check[k] for k in ("repository", "main", "research"))
        client = Pulls(args.name, repo)
        key = f"proposal/{args.name}/{tip}"
        body = (
            f"Review the accepted research snapshot `{tip}` against `{main}`.\n\n"
            f"[Benchmark receipt]({origin}/receipts/{args.receipt})\n\n"
            f"SHA-256 `{args.receipt}`\n\n"
            "Review the measured gains, regressions and rollout risks before merging."
        )
        binding = dict(
            repository=repo,
            main=main,
            research=tip,
            receipt=args.receipt,
            origin=origin,
        )
        prior = db.execute(
            "SELECT changes FROM arc_audit WHERE request=%s", (key,)
        ).fetchone()
        if prior and prior["changes"] != binding:
            raise ValueError("conflicting draft intent")
        if not prior:
            audit(db, key, args.name, "draft-intent", "cli", args.reason, binding)
    # Only the first caller may issue a POST. A crash anywhere beyond this
    # commit makes subsequent invocations lookup-only, even on an empty list.
    with db.transaction():
        checked(db, args)
        branch = promotion.branch(tip)
        query = urlencode(
            dict(
                state="all",
                base="main",
                head=repo.split("/")[0] + ":" + branch,
                per_page=2,
            )
        )
        rows = client.call("?" + query)
        if not isinstance(rows, list) or len(rows) > 1 or (not rows and prior):
            raise ValueError("reconcile draft intent manually")
        with enrollment.open_repository(args.name, repo) as git:
            if rows:
                result = rows[0]
            else:
                git.git("fetch", "--no-tags", "--depth=1", git.remote, tip)
                promotion.freeze(git.git, git.remote, main, tip)
                result = client.call(
                    data=dict(
                        head=branch,
                        base="main",
                        draft=True,
                        title="Review accepted research " + tip[:12],
                        body=body,
                    )
                )
            url = verify_pr(result, check, body)
            if not promotion.inspect(git.git, git.remote, main, tip):
                raise ValueError("snapshot unavailable")
        completed = db.execute(
            "SELECT changes FROM arc_audit WHERE request=%s", (key + "/opened",)
        ).fetchone()
        if completed:
            if completed["changes"]["url"] != url:
                raise ValueError("draft identity changed")
        else:
            audit(
                db,
                key + "/opened",
                args.name,
                "draft-opened",
                "cli",
                args.reason,
                dict(binding, url=url),
            )
        return dict(url=url, receipt=args.receipt)
