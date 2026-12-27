"""Validate or issue one short-lived read lease for an isolated ARC preview."""

import argparse
import json
import re
import subprocess
import time
from pathlib import Path

STACK = re.compile("u[0-9a-f]{19}")
NAME = "arc-preview-git-read"

# The preview's per-repository header never leaves the pod.
VERIFIER = """
import hashlib, json, os, sys
from arc_lab.controller.repository import app_connection
preview, release, name, number = sys.argv[1:]
if os.environ["ARC_GIT_STACK"] != preview or os.environ["ARC_RELEASE"] != release:
    raise ValueError("unexpected preview")
_, header = app_connection("preview",name,{"repository":name,"id":number})
print(hashlib.sha256(header.encode()).hexdigest())
"""

# Keep the directory, secret material and inventory inside management.
TARGET = """
from pathlib import Path
import json, os, sys, time
from provisioner.branches import fresh_bindings
from provisioner.github import Repository
source, name, number, owner = sys.argv[1:]
now = int(time.time())
routes = json.loads(Path("/fleet/source.json").read_bytes())
bindings = fresh_bindings(routes, now)
(binding,) = [b for b in bindings.values() if b.stack == source and b.github == int(owner)]
inventory = json.loads(Path("/inventory/repositories.json").read_bytes())
entry = inventory["users"][binding.uid]
if not 0 <= now - inventory["issued"] < 90 or entry["state"] != "ready":
    raise ValueError("source inventory not current")
if name in json.loads(os.environ["ARC_RESERVED_REPOSITORIES"]):
    raise ValueError("reserved repository")
(target,) = [Repository(**t) for t in entry["targets"].values()
             if t["repository"] == int(number) and t["owner"] == binding.github
             and t["full_name"].lower() == name]
print(json.dumps(vars(target)))
"""


def kubectl(*args, data=None):
    return subprocess.check_output(
        ["kubectl", *args], text=True, input=data, timeout=20
    ).strip()


def prepare(args):
    state = json.loads((args.directory / "preview.json").read_text())
    preview = state["stack"]
    source = args.source
    name = args.repository
    if not (
        STACK.fullmatch(preview)
        and STACK.fullmatch(source)
        and preview != source
        and re.fullmatch("[a-z0-9-]+/[a-z0-9._-]+", name)
        and re.fullmatch("[a-f0-9]{40}", state["release"])
        and 1 <= args.seconds <= 3600
        and args.owner_id > 0
        and args.repository_id > 0
    ):
        raise ValueError("invalid preview, owner, repository or lease duration")
    ns = f"arc-{preview}-controller"
    namespace = json.loads(kubectl("get", "namespace", ns, "-o", "json"))
    if (
        namespace["metadata"]["labels"].get("arc.io/preview") != preview
        or namespace["status"]["phase"] != "Active"
    ):
        raise ValueError("not a live preview")
    target = json.loads(
        kubectl(
            "-n",
            "arc-router",
            "exec",
            "deploy/arc-router",
            "-c",
            "source",
            "--",
            "python3",
            "-B",
            "-c",
            TARGET,
            source,
            name,
            str(args.repository_id),
            str(args.owner_id),
        )
    )
    if not (
        target["owner"] == args.owner_id
        and target["repository"] == args.repository_id
        and target["full_name"].lower() == name
        and target["installation"] > 0
    ):
        raise ValueError("incorrect source target")
    verifier = kubectl(
        "-n",
        ns,
        "exec",
        "deploy/arc-preview-controller",
        "-c",
        "controller",
        "--",
        "python3",
        "-B",
        "-c",
        VERIFIER,
        preview,
        state["release"],
        name,
        str(args.repository_id),
    )
    if not re.fullmatch("[a-f0-9]{64}", verifier):
        raise ValueError("invalid verifier")
    now = int(time.time())
    grant = {
        "source": source,
        "preview": preview,
        "issued": now,
        "expires": now + args.seconds,
        "target": target,
        "verifier": verifier,
    }
    return {
        "apiVersion": "v1",
        "kind": "Secret",
        "immutable": True,
        "metadata": {
            "name": NAME,
            "namespace": "arc-router",
            "labels": {"arc.io/preview": preview},
        },
        "stringData": {"grant.json": json.dumps(grant)},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--repository-id", type=int, required=True)
    parser.add_argument("--owner-id", type=int, required=True)
    parser.add_argument("--seconds", type=int, default=900)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    secret = prepare(args)
    if args.create:
        pod = json.loads(
            kubectl("-n", "arc-router", "get", "deployment", "arc-router", "-o", "json")
        )
        (source,) = [
            c
            for c in pod["spec"]["template"]["spec"]["containers"]
            if c["name"] == "source"
        ]
        if not any(
            m["mountPath"] == "/preview-reads" and m.get("readOnly")
            for m in source["volumeMounts"]
        ):
            raise SystemExit(
                "Deploy the reviewed source reader before issuing a lease."
            )
    flags = [] if args.create else ["--dry-run=server"]
    print(
        kubectl(
            "-n",
            "arc-router",
            "create",
            *flags,
            "-f",
            "-",
            "-o",
            "name",
            data=json.dumps(secret),
        )
    )
    print(
        "Created" if args.create else "Dry run only",
        secret["metadata"]["labels"]["arc.io/preview"],
        args.repository,
        args.seconds,
        "seconds",
    )


if __name__ == "__main__":
    main()
