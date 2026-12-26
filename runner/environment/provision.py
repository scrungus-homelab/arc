"""Provision one catalog request. Run outside the ARC web/controller process.

The caller supplies a verified, content-addressed input directory and a
publisher. The disposable build and probe containers get neither DB access
nor credentials. The publisher must independently bind the image ID to the
published OCI digest. Local rehearsals use a disposable image store instead.
"""

import re
import subprocess
import tempfile
from pathlib import Path

from arc_lab.controller import environment_queue as queue, environments
from arc_lab.environment_recipe import recipe

from .builder import Archive, compose, probe
from .browser_check import LoopbackDenied, verify_preview


def import_archive(db, base, directory, descriptor, source):
    """Operator-side import. The approved descriptor is independent of the bytes."""
    recipe(base, [descriptor])
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        staged = Path(tmp) / "input"
        descriptor.stage(Path(source), staged)
        staged.replace(directory / descriptor.sha256)
    return environments.register(db, base, descriptor)


def verify(image, tool):
    """Only fixed, local probes are permitted. Never execute an agent's check string."""
    if tool.name == "python-deps":
        probe(
            image,
            ["/opt/environment/python-deps/bin/python", "-I", "-m", "pip", "check"],
        )
        return
    if tool.name == "node-deps":
        probe(
            image,
            [
                "sh",
                "-ec",
                'export PATH=/opt/environment/node/bin:$PATH; exec npm "$@"',
                "verify",
                "ls",
                "--prefix=/opt/environment/node-deps",
                "--offline",
                "--ignore-scripts",
                "--all",
            ],
        )
        return
    if tool.name == "cargo-deps":
        probe(
            image,
            [
                "sh",
                "-ec",
                "test -s /opt/environment/cargo-deps/config.toml && test -d /opt/environment/cargo-deps/vendor",
            ],
        )
        return
    binary = (
        "/opt/environment/"
        + tool.name
        + "/bin/"
        + ("rustc" if tool.name == "rust" else tool.name)
    )
    option = "version" if tool.name == "go" else "--version"
    output = probe(image, [binary, option]).strip()
    if not re.search(r"(?<![0-9.])" + re.escape(tool.version) + r"(?![0-9.])", output):
        raise ValueError("unexpected tool version")
    if tool.name == "obscura":
        verify_preview(image)


def run_one(db, campaign, base, directory, publish):
    if not db.autocommit or db.info.transaction_status:
        raise ValueError("provisioning must run outside any database transaction")
    job = queue.claim(db, campaign, base)
    if job is None:
        return None
    stage = "resolving"
    try:
        inputs = [(Archive(**t), Path(directory) / t["sha256"]) for t in job["inputs"]]
        if recipe(base, [a for a, _ in inputs]) != job["recipe"]:
            raise ValueError("recipe changed")
        if not all(path.is_file() for _, path in inputs):
            raise FileNotFoundError()
        stage = queue.transition(db, job, stage)
        with compose(base, inputs) as image:
            stage = queue.transition(db, job, stage)
            for tool, _ in inputs:
                verify(image, tool)
            manifest = publish(image, job["recipe"])
        return queue.transition(
            db,
            job,
            stage,
            manifest=manifest,
            checks=environments.inventory(job["inputs"]),
        )
    except LoopbackDenied:
        failure = "loopback"
    except subprocess.TimeoutExpired:
        failure = "timeout"
    except FileNotFoundError:
        failure = "fetch"
    except (OSError, subprocess.CalledProcessError, ValueError):
        failure = "verification" if stage == "verifying" else "integrity"
    return queue.transition(db, job, stage, failure=failure)
