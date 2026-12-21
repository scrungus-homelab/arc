"""Load an operator-approved project from Git, independent of the candidate tree."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

from .core import ROOT, Lab, pack, revision


@dataclass(frozen=True)
class Context:
    home: Path
    repo: Path
    revision: str
    manifest: dict


def configure(commands):
    parser = commands.add_parser("project")
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("register", "inspect", "evaluate", "run"):
        cmd = actions.add_parser(action)
        cmd.add_argument("name")
        if action == "register":
            cmd.add_argument("repo", type=Path)
            cmd.add_argument("--revision", required=True)
        elif action == "evaluate":
            cmd.add_argument("baseline")
            cmd.add_argument("candidate")
        if action in ("run", "evaluate"):
            cmd.add_argument("args", nargs=argparse.REMAINDER)


def git(repo, *args):
    try:
        return subprocess.check_output(["git", "--no-replace-objects", "-C", repo, *args])
    except subprocess.CalledProcessError as exc:
        raise ValueError("project Git object unavailable") from exc


def commit(repo, value):
    if not re.fullmatch("[0-9a-f]{40}", value) or git(repo, "cat-file", "-t", value) != b"commit\n":
        raise ValueError("expected full Git commit")
    return value


def snapshot(repo, pin, root):
    tree = git(repo, "ls-tree", "-rz", commit(repo, pin) + ":.arc")
    remaining = 16 * 1024 * 1024
    for entry in tree.rstrip(b"\0").split(b"\0"):
        meta, path = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        parts = path.decode().split("/")
        if (mode not in ("100644", "100755") or kind != "blob"
                or any(p.lower() in ("", ".", "..", ".git", "__pycache__") for p in parts)):
            raise ValueError("unsupported project file")
        remaining -= int(git(repo, "cat-file", "-s", oid))
        if remaining < 0:
            raise ValueError("project exceeds 16 MiB")
        target = root.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(git(repo, "cat-file", "blob", oid))
        target.chmod(int(mode[-3:], 8))
    manifest = json.loads((root / "project.json").read_text())
    if (not isinstance(manifest, dict) or manifest.get("api") != 1
            or not isinstance(manifest.get("evaluator"), str) or not manifest["evaluator"]
            or not (root / "project.py").is_file()):
        raise ValueError("invalid project API v1")
    return manifest


def dispatch(args):
    if not re.fullmatch("[a-z][a-z0-9-]{0,62}", args.name):
        raise ValueError("invalid project name")
    home = Path(args.home).resolve()
    registry = home / "projects"
    record = registry / (args.name + ".json")
    registering = args.action == "register"
    if registering:
        repo, pin = args.repo.resolve(strict=True), args.revision
    else:
        saved = json.loads(record.read_text())
        repo, pin = Path(saved["repo"]), saved["revision"]
    if home.is_relative_to(repo):
        raise ValueError("use an external --home for project state")
    with tempfile.TemporaryDirectory(prefix="arc-project-") as tmp:
        manifest = snapshot(repo, pin, Path(tmp))
        if manifest.get("name") != args.name:
            raise ValueError("project name mismatch")
        binding = dict(repo=str(repo), revision=pin, manifest=manifest)
        if registering:
            registry.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=registry, delete=False) as file:
                file.write(pack(binding).encode())
            Path(file.name).replace(record)
        elif binding != saved:
            raise ValueError("registered project changed")
        if args.action in ("register", "inspect"):
            print(pack(binding))
            return
        if args.action == "evaluate":
            commit(repo, args.baseline)
            commit(repo, args.candidate)
        # The project is trusted controller code. Ignore ambient Python import paths.
        child = "import sys; sys.path[:0]=sys.argv[1:3]; from arc_lab.project import invoke; invoke()"
        result = subprocess.run([sys.executable, "-I", "-B", "-c", child, str(ROOT), tmp,
                                 str(home), pack(binding), pack(vars(args))])
        raise SystemExit(result.returncode)


def invoke():
    _, _, root, home, binding, args = sys.argv
    saved, options = json.loads(binding), json.loads(args)
    context = Context(Path(home), Path(saved["repo"]), saved["revision"], saved["manifest"])
    module = runpy.run_path(str(Path(root) / "project.py"))
    if options["action"] == "run":
        return module["run"](context, options["args"])
    base, tip = options["baseline"], options["candidate"]
    result = module["evaluate"](context, base, tip, options["args"])
    if (not isinstance(result, dict) or result.get("verdict") not in ("passed", "failed", "measured")
            or not isinstance(result.get("evidence"), dict) or not result["evidence"]):
        raise ValueError("invalid evaluator result")
    receipt = dict(project=context.manifest, revision=context.revision, framework=revision(),
                   baseline=base, candidate=tip, verdict=result["verdict"], evidence=result["evidence"])
    json.dumps(receipt, allow_nan=False)
    print(pack(dict(receipt=Lab(home).blob(pack(receipt).encode()), **receipt)))
    if result["verdict"] == "failed":
        raise SystemExit(1)
