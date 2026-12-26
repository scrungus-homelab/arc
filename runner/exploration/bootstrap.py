"""Single-process init container for the isolated arc-synthetic dashboard."""

import json
import os
import subprocess
import tempfile
import uuid
import time
import psycopg
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from arc_lab.controller import control, graph, live, storage
from arc_lab.controller.repository import Repository

from .benchmark import BASE, REFINED, TRIAL
from .campaign import OfflineJobs, simulate_jobs

NAME = "exploration-demo"
REPO = "synthetic/exploration-demo"
SOURCE = "offline-exploration-v1"
STAGING = {
    "POD_NAMESPACE": "arc-synthetic",
    "PGHOST": "synthetic-state-rw",
    "PGDATABASE": "synthetic",
    "PGUSER": "synthetic",
    "ARC_FIXTURES": "1",
}


def check_environment():
    if any(os.getenv(k) != v for k, v in STAGING.items()):
        raise RuntimeError("requires the dedicated arc-synthetic init container")
    if any(
        os.getenv(k)
        for k in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "ARC_SUBSCRIPTION_IMAGE")
    ) or any(
        json.loads(os.getenv(k, "{}")) != {}
        for k in ("ARC_GIT_PROJECTS", "ARC_REPOSITORIES")
    ):
        raise RuntimeError("unexpected connection overrides or live configuration")


def change(db, action, **fields):
    return control.change(
        db,
        dict(
            name=NAME,
            action=action,
            request=str(uuid.uuid4()),
            reason="Bounded synthetic exploration with offline receipts",
            **fields,
        ),
        SOURCE,
    )


def explore(db, directory):
    def git(*args):
        return subprocess.check_output(
            ["git", "-C", directory, *args],
            env={"PATH": os.environ["PATH"], "HOME": directory},
            text=True,
        ).strip()

    git("init", "-q", "-b", "main")
    for path, contents in BASE.items():
        Path(directory, path).write_text(contents)
    git("add", ".")
    git(
        "-c",
        "user.name=ARC",
        "-c",
        "user.email=demo@example.invalid",
        "commit",
        "-qm",
        "Baseline",
    )
    git("branch", "arc/research")
    base = git("rev-parse", "main")

    @contextmanager
    def local(name, repository):
        if (name, repository) != (NAME, REPO):
            raise ValueError("unexpected campaign")
        with tempfile.TemporaryDirectory() as root:
            yield Repository(root, directory, dict(PATH=os.environ["PATH"], HOME=root))

    runtime = OfflineJobs(lambda: db)
    executor = live.Live(None)
    simulate_jobs(executor)
    executor.repository = local
    executor.agent = executor.evaluator = runtime
    backend = SimpleNamespace(live=executor, fixtures=False, identity={"image": SOURCE})
    leader = control.Coordinator(db, os.getenv("ARC_RELEASE", SOURCE), backend)
    settings = dict(
        repository=REPO,
        package=base,
        model="demo",
        turns=3,
        budget=21,
        objective="Reduce comparisons on sorted key lookups.",
    )
    policy = dict(
        settings,
        base=base,
        paths=list(TRIAL),
        reserve=5,
        effort="low",
        evaluator="registry.lab/arc/evaluator@sha256:" + "b" * 64,
    )
    # Only this short-lived process binds the disposable Git remote. No deploy
    # keys, Kubernetes clients or live inference profiles are used.
    with patch.object(
        live, "registration", lambda n, r: (n, r) == (NAME, REPO)
    ), patch("arc_lab.controller.resources.check_quota", return_value={}), patch.dict(
        os.environ,
        ARC_CHECKS_IMAGE=policy["evaluator"],
        ARC_SUBSCRIPTION_IMAGE="registry.lab/arc/subscription@sha256:" + "a" * 64,
    ):
        created = change(db, "create", mode="subscription", **settings)
        db.execute("UPDATE arc_campaign SET evaluator_grant=%s WHERE name=%s", (json.dumps(policy), NAME))
        change(db, "approve", revision=created["revision"])
        for _ in range(60):
            leader.tick()
            (row,) = control.campaigns(db)
            if row["desired"] != "running" or row["blockers"]:
                break

    head = git("rev-parse", "arc/research")
    dashboard = graph.view(db, NAME)
    nodes = dashboard["nodes"]
    if not (
        row["desired"] == "paused"
        and row["activity"] == "completed"
        and not row["blockers"]
        and not row["unknowns"]
        and row["approved"] is None
        and row["spent"] == dashboard["usage"]["tokens"] == 21
        and len(runtime.dispatched) == 9
        and git("rev-parse", "main") == git("rev-parse", "arc/research^") == base
        and all(
            git("show", "arc/research:" + path) == text.strip()
            for path, text in REFINED.items()
        )
        and [n["body"] for n in nodes if n["kind"] == "acceptance"] == [head]
        and sorted(
            graph.artifact(db, NAME, n["id"])["verdict"]
            for n in nodes
            if n["kind"] == "evaluation"
        )
        == ["failed", "passed"]
    ):
        raise RuntimeError("synthetic campaign did not complete cleanly")


def bootstrap(db):
    # Caller owns a dedicated session and closes it immediately after return.
    with db.transaction():
        # A client disconnect can precede backend rollback and lock release.
        # Wait briefly for that teardown, but never run alongside a live writer.
        until = time.monotonic() + 2
        while not db.execute(
            "SELECT pg_try_advisory_xact_lock(%s) AS held", (control.LEADER,)
        ).fetchone()["held"]:
            if time.monotonic() >= until:
                raise RuntimeError("controller is active")
            time.sleep(0.05)
        db.execute("SET LOCAL search_path TO public")
        if db.execute(
            "SELECT to_regclass('public.arc_campaign') AS relation"
        ).fetchone()["relation"]:
            if db.execute(
                """SELECT 1 FROM arc_campaign c JOIN arc_audit a ON c.name=a.campaign
                    WHERE c.name=%s AND c.repository=%s AND c.activity='completed'
                    AND c.desired='paused' AND c.approved IS NULL AND c.spent>0
                    AND c.spent=(SELECT sum(tokens) FROM arc_usage WHERE campaign=c.name)
                    AND EXISTS (SELECT FROM arc_node WHERE campaign=c.name AND kind='acceptance')
                    AND a.source=%s AND a.action='create'""",
                (NAME, REPO, SOURCE),
            ).fetchone():
                return "already complete"
            raise RuntimeError("unrecognised existing campaign database")
        if db.execute("""SELECT 1 FROM pg_namespace n WHERE n.nspname !~ '^pg_'
            AND n.nspname <> 'information_schema' AND (n.nspname <> 'public'
            OR EXISTS (SELECT FROM pg_class WHERE relnamespace=n.oid)
            OR EXISTS (SELECT FROM pg_proc WHERE pronamespace=n.oid)
            OR EXISTS (SELECT FROM pg_type WHERE typnamespace=n.oid))""").fetchone():
            raise RuntimeError("requires a fresh staging database")
        storage.migrate(db)
        with tempfile.TemporaryDirectory() as directory:
            explore(db, directory)
        return "completed"


def main():
    check_environment()
    # Argo CD can finish applying the Cluster before the primary accepts clients.
    for attempt in range(30):
        try:
            connection = storage.connect()
            break
        except psycopg.OperationalError:
            if attempt == 29:
                raise
            time.sleep(2)
    with connection as db:
        if not db.execute(
            """SELECT current_database()='synthetic' AND current_user='synthetic'
            AND NOT rolsuper AND pg_get_userbyid(datdba)=current_user AS safe
            FROM pg_database, pg_roles WHERE datname=current_database() AND rolname=current_user"""
        ).fetchone()["safe"]:
            raise RuntimeError("unexpected database or owner")
        result = bootstrap(db)
    print(f"{NAME}: {result}")


if __name__ == "__main__":
    main()
