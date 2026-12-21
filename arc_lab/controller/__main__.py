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
    load = commands.add_parser(
        "import-history", help="Import a frozen copy using a reviewed project adapter"
    )
    load.add_argument("repo", type=Path)
    load.add_argument("source", type=Path)
    load.add_argument("--revision", required=True)
    load.add_argument("--repository", required=True)
    args = cli.parse_args()
    if args.command == "serve":
        from .server import serve

        return serve()
    with connect() as db:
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
