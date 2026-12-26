"""Canonical archive inputs shared by the controller and offline builder."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Tool:
    name: str
    version: str
    size: int
    sha256: str


def recipe(base, archives):
    if not re.fullmatch(r"[a-z0-9][a-z0-9./:_-]+@sha256:[a-f0-9]{64}", base):
        raise ValueError("pin the trusted sandbox base")
    if not 1 <= len(archives) <= 8 or len({a.name for a in archives}) != len(archives):
        raise ValueError("expected distinct tool requirements")
    for a in archives:
        if type(a.size) is not int or not 0 < a.size <= 256 << 20:
            raise ValueError("invalid artifact size")
        if (
            not re.fullmatch("[a-z][a-z0-9_-]{0,47}", a.name)
            or not re.fullmatch("[a-zA-Z0-9._+-]{1,80}", a.version)
            or not re.fullmatch("[a-f0-9]{64}", a.sha256)
        ):
            raise ValueError("invalid tool identity")
    payload = dict(
        builder=2,
        platform="linux/amd64",
        base=base,
        inputs=[asdict(a) for a in sorted(archives, key=lambda a: a.name)],
    )
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def shell_environment(inventory):
    """Expose tools only to agent commands, never to the launcher or MCP bridge."""
    names = []
    for entry in inventory:
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}@[a-zA-Z0-9._+-]{1,80}", entry):
            raise ValueError("invalid campaign inventory")
        name = entry.split("@")[0]
        if name.startswith("pip-"):
            name = "python-deps"
        if name.startswith("npm-"):
            name = "node-deps"
        if name not in names:
            names.append(name)
    paths = []
    env = {}
    for name in names:
        root = "/opt/environment/" + name
        if name == "rust":
            env.update(
                CARGO_NET_OFFLINE="true",
                CARGO_TARGET_DIR="/tmp/arc/target",
                CARGO_INCREMENTAL="0",
                CARGO_PROFILE_TEST_DEBUG="0",
            )
        if name == "cargo-deps":
            env["CARGO_HOME"] = root
        elif name == "node-deps":
            env["NODE_PATH"] = root + "/node_modules"
            paths.append(env["NODE_PATH"] + "/.bin")
        else:
            if name == "python-deps":
                env["VIRTUAL_ENV"] = root
            paths.append(root + "/bin")
    if paths:
        env["PATH"] = ":".join([*paths, "/usr/local/bin", "/usr/bin", "/bin"])
    return env


def package(key):
    """Typed package selector. Registry integrity and actual bytes are pinned by the resolver."""
    m = re.fullmatch(
        r"((?:pip|npm)-[a-z][a-z0-9_-]{0,42})@([0-9]+(?:\.[0-9]+){1,3})", key
    )
    if not m:
        return None
    return Tool(*m.groups(), len(key), hashlib.sha256(key.encode()).hexdigest())


def package_hosts(items):
    hosts = set()
    for tool in items:
        if tool["name"].startswith("pip-"):
            hosts.update(("pypi.org", "files.pythonhosted.org"))
        if tool["name"].startswith("npm-"):
            hosts.add("registry.npmjs.org")
    return hosts
