"""Extract package selectors only. Repository content never enters a fetch or build."""

import json
import re
import tomllib
from ..environment_recipe import package
from . import environments as env

FILES = {
    "Cargo.toml",
    "Cargo.lock",
    "go.mod",
    "requirements.txt",
    "pyproject.toml",
    "package.json",
    "package-lock.json",
}


def requirements(files, catalog):
    pins = {}
    for path, name in (("Cargo.toml", "rust"), ("go.mod", "go")):
        if path in files:
            tool = next(
                (
                    entry
                    for entry in sorted(catalog, reverse=True)
                    if entry.startswith(name + "@")
                ),
                None,
            )
            if tool:
                pins[name] = tool
    if files.get("Cargo.lock"):
        from hashlib import sha256

        deps = "cargo-deps@" + sha256(files["Cargo.lock"].encode()).hexdigest()[:12]
        if deps in catalog and "rust" in pins:
            pins["cargo-deps"] = deps

    def add(kind, name, version):
        key = kind + "-" + name.lower() + "@" + version
        if package(key):
            pins[key.split("@")[0]] = key

    lines = (files.get("requirements.txt") or "").splitlines()
    if files.get("pyproject.toml"):
        lines += (
            tomllib.loads(files["pyproject.toml"])
            .get("project", {})
            .get("dependencies", [])
        )
    for line in lines:
        match = re.fullmatch(r"([A-Za-z0-9_-]+)\s*==\s*([0-9.]+)", line.strip())
        if match:
            add("pip", *match.groups())
    if files.get("package.json"):
        pkg = json.loads(files["package.json"])
        lock = json.loads(files.get("package-lock.json") or "{}").get("packages", {})
        for field in ("dependencies", "devDependencies"):
            for name, v in pkg.get(field, {}).items():
                if re.fullmatch(r"[~^]?[0-9.]+", v):
                    version = lock.get("node_modules/" + name, {}).get("version", v)
                    if v[0].isdigit() and v != version:
                        raise ValueError("stale npm lock")
                    add("npm", name, version)
    return sorted(pins.values())


def plan(db, campaign, snapshot, changes=None):
    files = {
        **snapshot.get("development", {}),
        **snapshot.get("files", {}),
        **(changes or {}),
    }
    files = {k: v for k, v in files.items() if k in FILES and isinstance(v, str)}
    if not files:
        return []
    catalog = [
        row["tool"]
        for row in db.execute("SELECT tool FROM arc_environment_tool WHERE enabled")
    ]
    try:
        return requirements(files, catalog)
    except (AttributeError, ValueError, TypeError, IndexError, RecursionError):
        raise ValueError("Review the project manifest and lockfile.") from None


def discover(db, campaign, snapshot, base):
    try:
        with db.transaction():
            tools = plan(db, campaign, snapshot)
            if not tools:
                return
            current = env.current(db, campaign)
            if set(tools) <= set(current["inventory"]):
                return
            if db.execute(
                """SELECT 1 FROM arc_environment_plan p JOIN arc_environment e USING(campaign,build)
               WHERE campaign=%s AND p.base=%s AND p.requirements=%s::jsonb AND e.parent_epoch=%s""",
                (campaign, base, json.dumps(tools), current["epoch"]),
            ).fetchone():
                return
            env.submit(
                db,
                campaign,
                current["epoch"],
                tools,
                "controller",
                "Detected project requirements",
                base,
            )
    except ValueError:
        # Discovery cannot expand network authority. An agent may still use
        # the installed tools to inspect the project and request a correction.
        return


def candidate(db, w, changes, revision):
    if not FILES.intersection(changes):
        return "ready"
    c = w["campaign"]
    spec = w["spec"]
    current = env.current(db, c)
    after = plan(db, c, spec["snapshot"], changes)
    if not after or set(after) <= set(current["inventory"]):
        return "ready"
    if after == plan(db, c, spec["snapshot"]):
        return "ready"
    row = db.execute(
        """SELECT e.state,e.parent_epoch,p.candidate FROM arc_environment_plan p
        JOIN arc_environment e USING(campaign,build)
        WHERE p.operation=%s AND p.campaign=%s""",
        (w["operation"], c),
    ).fetchone()
    if row:
        if row["candidate"] != revision or row["parent_epoch"] != current["epoch"]:
            return "failed"
        return row["state"]
    env.submit(
        db,
        c,
        current["epoch"],
        after,
        "controller",
        "Verify candidate dependencies",
        spec["live"]["image"],
        candidate=revision,
        operation=w["operation"],
    )
    return "requested"


def accepted(db, c, op, revision):
    row = db.execute(
        """SELECT p.build,p.candidate,e.parent_epoch,e.state FROM arc_environment_plan p
        JOIN arc_environment e USING(campaign,build) WHERE p.campaign=%s AND p.operation=%s""",
        (c, op),
    ).fetchone()
    if row:
        if row["candidate"] != revision or row["state"] != "ready":
            raise ValueError("candidate environment mismatch")
        env.activate(db, c, row["parent_epoch"], row["build"])
