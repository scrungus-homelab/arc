"""Single disposable coordinator process for the two-revision mounted test."""

import json
import os
import re
import sys
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


def run(stack, config):
    # This file is the harness. Resolve all controller imports in the selected snapshot.
    tree = Path(config["tree"]).resolve()
    sys.path.insert(0, str(tree))
    from arc_lab.controller.mcp import api
    from arc_lab.controller.repository import Repository
    from arc_lab.controller.workspace import require
    from mounted_rehearsal import local_api, offline_template

    from arc_lab.controller import control, dispatch, live, live_jobs, storage, transfer

    require(Path(live.__file__).resolve().is_relative_to(tree))
    require(
        os.environ["ARC_TEST_POSTGRES"] == "1"
        and os.environ["ARC_TEST_DATABASE_CONTAINER"].startswith("arc-test-")
    )
    schema = config["schema"]
    require(re.fullmatch("test_[0-9a-f]{32}", schema))
    namespaces = config["namespaces"]
    require(
        len(namespaces) == 2
        and all(re.fullmatch("arc-probe-[0-9a-f]{12}", n) for n in namespaces)
    )
    root = Path(config["root"])
    local_api(stack, root, namespaces)
    # Seal the standard binding with the disposable CA. This fixture opens
    # no listener and its scripted agent never contacts the controller.
    stack.enter_context(patch.object(api, "CERTS", root))
    stack.enter_context(patch.dict(os.environ, ARC_MCP_HOST="offline.invalid"))
    stack.enter_context(patch.object(transfer, "CERTS", root / "arc-scheduler"))
    for module in (live, dispatch):
        stack.enter_context(patch.object(module, "template", offline_template))
    stack.enter_context(patch.object(live, "registration", return_value=True))
    backend = SimpleNamespace(
        live=live.Live(None), identity={"image": "synthetic"}, fixtures=False
    )
    backend.live.agent = live_jobs.Runtime(None, namespaces[0])
    backend.live.evaluator = live_jobs.Runtime(None, namespaces[1])

    @contextmanager
    def local(name, project):
        require(project == "owner/" + name and name in ("demo", "second"))
        with tempfile.TemporaryDirectory() as path:
            yield Repository(
                path, config["repos"][name], dict(PATH=os.environ["PATH"], HOME=path)
            )

    backend.live.repository = local
    db = stack.enter_context(storage.connect())
    db.execute("SET search_path TO " + schema)
    storage.migrate(db)
    leader = control.Coordinator(db, config["release"], backend)
    poll = dispatch.poll
    interrupted = False

    def observe(*args, **kwargs):
        nonlocal interrupted
        response = poll(*args, **kwargs)
        if (
            config["interrupt"]
            and response
            and response[0] == "completed"
            and args[2]["role"] == "worker"
        ):
            interrupted = True
            raise OSError("simulate lost delivery after durable collection")
        return response

    stack.enter_context(patch.object(dispatch, "poll", observe))
    for line in sys.stdin:
        require(line == "tick\n")
        leader.tick()
        print("interrupted" if interrupted else "ok", flush=True)
        if interrupted:
            break


if __name__ == "__main__":
    with ExitStack() as stack:
        run(stack, json.loads(sys.stdin.readline()))
