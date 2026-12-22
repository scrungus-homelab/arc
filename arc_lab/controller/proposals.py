"""Operator-only draft publication. No scheduler or web request can invoke this."""

import http.client
import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode

from .. import promotion
from . import enrollment
from .storage import audit, encode


class Pulls:
    def __init__(self, name, repository):
        self.repo = repository
        self.token = (Path("/proposal-keys") / name / "token").read_text().strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", self.token):
            raise ValueError("missing proposal credential")

    def call(self, query="", data=None):
        conn = http.client.HTTPSConnection("api.github.com", timeout=30)
        try:
            conn.request(
                "POST" if data else "GET",
                "/repos/" + self.repo + "/pulls" + query,
                body=encode(data) if data else None,
                headers={
                    "Authorization": "Bearer " + self.token,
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
