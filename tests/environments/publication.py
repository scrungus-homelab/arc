"""Run only against an explicitly supplied disposable database and test image."""

import json, os, sys
from pathlib import Path
from uuid import uuid4
from arc_lab.controller import environment_bridge as rpc, live_jobs
from runner.environment import service
from test_environment_dispatch import Dispatch
from psycopg.types.json import Jsonb


def rehearse(root, base, requirements):
    assert os.environ["ARC_TEST_POSTGRES"] == "1"
    d = Dispatch("test_queue_and_pins")
    d.base = base
    d.setUp()
    db = d.db
    config = json.loads((root / "catalog.json").read_text())
    tools = config["public"] + config["private"].get("arc-controller", [])

    def call(action, **kwargs):
        return json.loads(
            json.dumps(
                rpc.handle(db, dict(action=action, base=base, **kwargs), base),
                default=str,
            )
        )

    def transition(job, stage, **kwargs):
        return call("transition", job=job, stage=stage, **kwargs)

    try:
        db.execute(
            "UPDATE arc_campaign SET external_hosts=%s WHERE name='first'",
            (Jsonb(["registry.npmjs.org", "pypi.org", "files.pythonhosted.org"]),),
        )
        call("inventory", tools=tools)
        d.request(*requirements)
        job = call("claim")
        ns = "arc-controller"
        result = service.reconcile(
            root, ns, base, job, [service.Archive(**i) for i in tools], transition
        )
        assert result == "ready", result
        pin = d.env.pin(db, "first", base, "mastermind")
        image = d.env.image_for(dict(environment=pin, live=dict(image=base)))
        body = live_jobs.template(
            image,
            dict(role="mastermind", operation=str(d.op), timeout=5),
            dict(manifest="f" * 64, workspace=str(uuid4())),
        )
        db.execute(
            "UPDATE arc_work SET spec=spec||%s WHERE operation=%s",
            (Jsonb(dict(environment=pin)), d.op),
        )
        db.execute(
            "UPDATE arc_turn SET spec=%s WHERE operation=%s", (Jsonb(body), d.op)
        )
        grants = service.authorized(root, ns, base, call("grants"))
        assert body["metadata"]["name"] in grants
        print(json.dumps(dict(image=image, grants=grants, job=body)))
    finally:
        d.doCleanups()


if __name__ == "__main__":
    rehearse(Path(sys.argv[1]), sys.argv[2], sys.argv[3:])
