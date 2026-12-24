import argparse
import json
import runpy
import tempfile
from pathlib import Path

from arc_lab.project import snapshot

from .storage import connect, migrate


def main():
    cli = argparse.ArgumentParser()
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    commands.add_parser("serve")
    notes = commands.add_parser(
        "knowledge-notes",
        help="Project reviewed claims into a dedicated Markdown directory",
    )
    notes.add_argument("name")
    notes.add_argument("directory", type=Path)
    notes.add_argument("--propose-edits", action="store_true")
    workspaces = commands.add_parser(
        "workspaces", help="Report claims and retained evidence"
    )
    workspaces.add_argument(
        "--apply", action="store_true", help="Retire expired verified claim copies"
    )
    load = commands.add_parser(
        "import-history", help="Import a frozen copy using a reviewed project adapter"
    )
    load.add_argument("repo", type=Path)
    load.add_argument("source", type=Path)
    load.add_argument("--revision", required=True)
    load.add_argument("--repository", required=True)
    check = commands.add_parser(
        "preflight",
        help="Verify repository access and campaign gates without starting work",
    )
    check.add_argument("name")
    promotion = commands.add_parser(
        "promotion-check", help="Check an accepted proposal without publishing"
    )
    promotion.add_argument("name")
    draft = commands.add_parser(
        "promotion-draft", help="Publish one reviewed draft or reconcile it"
    )
    draft.add_argument("name")
    draft.add_argument("--receipt", required=True)
    draft.add_argument("--revision", required=True, type=int)
    draft.add_argument("--reason", required=True)
    benchmark = commands.add_parser(
        "promotion-benchmark", help="Request one independent mounted comparison"
    )
    benchmark.add_argument("name")
    benchmark.add_argument("--comparison", required=True)
    benchmark.add_argument("--revision", required=True, type=int)
    benchmark.add_argument("--reason", required=True)
    grant = commands.add_parser(
        "review-allowance",
        help="Record a new owner-approved ceiling for a frozen import",
    )
    grant.add_argument("name")
    for key in ("revision", "ceiling", "spent"):
        grant.add_argument("--" + key, required=True, type=int)
    for key in ("source", "operation", "evidence", "reason"):
        grant.add_argument("--" + key, required=True)
    review = commands.add_parser(
        "review-import",
        help="Record a verified historical finding without authorizing execution",
    )
    review.add_argument("name")
    review.add_argument("--revision", required=True, type=int)
    for key in ("source", "finding", "evidence", "reason"):
        review.add_argument("--" + key, required=True)
    bind = commands.add_parser(
        "bind-package", help="Bind a reviewed package without starting work"
    )
    bind.add_argument("name")
    bind.add_argument("--revision", required=True, type=int)
    for key in ("package", "evidence", "reason"):
        bind.add_argument("--" + key, required=True)
    capacity = commands.add_parser(
        "resources",
        help="Validate proposed evaluator limits without changing the campaign",
    )
    capacity.add_argument("name")
    capacity.add_argument("--request", type=json.loads)
    args = cli.parse_args()
    if args.command == "serve":
        from .server import serve

        return serve()
    with connect() as db:
        if args.command == "knowledge-notes":
            from .knowledge_notes import MarkdownNotes, project

            print(
                json.dumps(
                    project(
                        db, args.name, MarkdownNotes(args.directory), args.propose_edits
                    )
                )
            )
            return
        if args.command == "review-allowance":
            from .enrollment import allowance

            print(json.dumps(allowance(db, args), sort_keys=True))
            return
        if args.command == "promotion-draft":
            from .proposals import publish

            print(json.dumps(publish(db, args), sort_keys=True))
            return
        if args.command == "promotion-benchmark":
            from .qualification import request

            print(json.dumps(request(db, args), sort_keys=True))
            return
        if args.command == "promotion-check":
            from .enrollment import promotion_check

            print(json.dumps(promotion_check(db, args.name), sort_keys=True))
            return
        if args.command == "resources":
            from . import live, resources

            row = db.execute(
                "SELECT * FROM arc_campaign WHERE name=%s", (args.name,)
            ).fetchone()
            if not row:
                raise ValueError("unknown campaign")
            policy = live.policy(row)
            if "resource_ceiling" not in policy:
                raise ValueError("no reviewed resource limits")
            cap = policy["resource_ceiling"]
            request = (
                args.request
                if args.request is not None
                else row["config"].get("resources", {})
            )
            print(
                json.dumps(
                    dict(
                        request=request,
                        ceiling=cap,
                        effective=resources.effective(cap, request),
                        quota=resources.check_quota(resources.effective(cap, request)),
                    )
                )
            )
            return
        if args.command == "workspaces":
            from . import retention
            from .jobs import Kubernetes

            backend = Kubernetes()
            if backend.live is None:
                raise ValueError("workspace runtime required")
            print(
                json.dumps(
                    dict(
                        artifacts=retention.report(db),
                        claims=list(retention.inventory(db, backend.live, args.apply)),
                    ),
                    default=str,
                )
            )
            return
        if args.command in ("preflight", "review-import", "bind-package"):
            from . import enrollment

            if args.command == "bind-package":
                print(json.dumps(enrollment.bind_package(db, args)))
                return
            result = (
                enrollment.preflight(db, args.name)
                if args.command == "preflight"
                else enrollment.review(db, args)
            )
            print(json.dumps(result, sort_keys=True))
            return
        migrate(db)
        if args.command == "import-history":
            from .legacy import Inventory

            inv = Inventory(args.source)
            with tempfile.TemporaryDirectory() as root:
                manifest = snapshot(args.repo, args.revision, Path(root))
                module = runpy.run_path(str(Path(root) / "import_history.py"))
                values = module["collect"](inv)
                print(
                    json.dumps(
                        inv.save(
                            db,
                            manifest["name"],
                            args.repository,
                            args.revision,
                            **values,
                        )
                    )
                )


if __name__ == "__main__":
    main()
