"""Read-only Git verification and revision-bound operator review."""

import json
import os
import re
import uuid

from psycopg.types.json import Jsonb

from . import live
from .repository import open_repository, BRANCH
from .storage import audit, digest, encode


def verify(name):
    repo = json.loads(os.environ["ARC_REPOSITORIES"])[name]
    if not live.registration(name, repo):
        raise ValueError("missing repository deploy key")
    with open_repository(name, repo) as git:
        heads = git.heads()
    if BRANCH not in heads or "refs/heads/main" not in heads:
        raise ValueError("verify main and arc/research before enrollment")
    return dict(repository=repo, main=heads["refs/heads/main"], research=heads[BRANCH])


def review(db, args):
    """Resolve one historical finding with evidence. Never alter usage, budget or approval."""
    refs = verify(args.name)
    if not re.fullmatch("[0-9a-f]{64}", args.evidence) or not args.reason.strip():
        raise ValueError("provide evidence SHA-256 and review reason")
    with db.transaction():
        c = db.execute(
            "SELECT * FROM arc_campaign WHERE name=%s FOR UPDATE", (args.name,)
        ).fetchone()
        if (
            not c
            or c["mode"] != "subscription"
            or c["desired"] != "paused"
            or c["revision"] != args.revision
            or refs["repository"] != c["repository"]
            or c["source_digest"] != args.source
            or args.finding not in c["blockers"]
            or args.finding not in c["report"]["blockers"]
            or db.execute(
                "SELECT 1 FROM arc_work WHERE campaign=%s", (args.name,)
            ).fetchone()
        ):
            raise ValueError(
                "expected paused, unused import with matching finding and revision"
            )
        blockers = c["blockers"].copy()
        blockers.remove(args.finding)
        db.execute(
            """UPDATE arc_campaign SET blockers=%s,approved=NULL,approval_binding=NULL,
                      revision=revision+1,updated=now() WHERE name=%s""",
            (Jsonb(blockers), args.name),
        )
        audit(
            db,
            str(uuid.uuid4()),
            args.name,
            "import-review",
            "operator",
            args.reason,
            dict(
                refs=refs,
                finding=args.finding,
                source=args.source,
                evidence=args.evidence,
                revision=args.revision,
            ),
        )
        return dict(name=args.name, remaining=blockers, revision=args.revision + 1)


def preflight(db, name):
    refs = verify(name)
    c = db.execute("SELECT * FROM arc_campaign WHERE name=%s", (name,)).fetchone()
    if not c:
        return dict(refs, registered=False)
    result = dict(
        refs,
        registered=True,
        desired=c["desired"],
        revision=c["revision"],
        package=c["package"],
        unknowns=c["unknowns"],
        remaining=live.remaining(c),
        blockers=c["blockers"],
        source=c["source_digest"],
        eligible=False,
    )
    if c["repository"] != refs["repository"]:
        raise ValueError("repository binding mismatch")
    if live.ready(c):
        policy = live.policy(c)
        with open_repository(name, c["repository"]) as git:
            snap = git.snapshot(refs["research"], policy["paths"])
        result.update(
            policy=digest(encode(policy)),
            source_bytes=len(encode(snap)),
            eligible=c["desired"] == "paused" and len(encode(snap)) <= 75000,
        )
    return result


def bind_package(db, args):
    """Explicitly activate a reviewed GitOps package on a paused import."""
    refs = verify(args.name)
    configured = json.loads(os.environ["ARC_CAMPAIGNS"])[args.name]
    if (
        not args.reason.strip()
        or not re.fullmatch("[0-9a-f]{64}", args.evidence)
        or not re.fullmatch(live.PIN, args.package)
        or configured["package"] != args.package
        or configured["repository"] != refs["repository"]
        or configured["base"] != refs["research"]
        or not re.fullmatch(live.IMAGE.format("evaluator"), configured["evaluator"])
    ):
        raise ValueError(
            "reviewed policy, evaluator, research ref and evidence required"
        )
    with open_repository(args.name, refs["repository"]) as repo:
        repo.git("fetch", "--depth=1", "--no-tags", repo.remote, args.package)
        manifest = json.loads(repo.git("show", args.package + ":.arc/project.json"))
        if (
            manifest.get("api") != 1
            or manifest.get("name") != args.name
            or not manifest.get("evaluator")
        ):
            raise ValueError("wrong project manifest")
    with db.transaction():
        c = db.execute(
            "SELECT * FROM arc_campaign WHERE name=%s FOR UPDATE", (args.name,)
        ).fetchone()
        if (
            not c
            or c["mode"] != "subscription"
            or c["desired"] != "paused"
            or c["revision"] != args.revision
            or c["repository"] != refs["repository"]
            or db.execute(
                "SELECT 1 FROM arc_work WHERE campaign=%s AND state NOT IN ('failed','finished')",
                (args.name,),
            ).fetchone()
        ):
            raise ValueError("pause, drain and verify the campaign revision")
        db.execute(
            """UPDATE arc_campaign SET package=%s,approved=NULL,approval_binding=NULL,
                   revision=revision+1,updated=now() WHERE name=%s""",
            (args.package, args.name),
        )
        audit(
            db,
            str(uuid.uuid4()),
            args.name,
            "bind-package",
            "operator",
            args.reason,
            dict(
                before=c["package"],
                after=args.package,
                evaluator=configured["evaluator"],
                refs=refs,
                evidence=args.evidence,
                revision=args.revision,
            ),
        )
        return dict(name=args.name, package=args.package, revision=args.revision + 1)
