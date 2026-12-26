import json
import os
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Service(unittest.TestCase):
    def test_bound_admission(self):
        from test_environment_dispatch import Dispatch
        from arc_lab.controller import environment_bridge as rpc, live_jobs
        from arc_lab.environment_recipe import Tool
        from runner.environment import service
        from psycopg.types.json import Jsonb

        d = Dispatch("test_queue_and_pins")
        d.setUp()
        self.addCleanup(d.doCleanups)
        db = d.db

        def call(action, **params):
            data = json.loads(
                json.dumps(dict(action=action, base=d.base, **params), default=str)
            )
            return json.loads(json.dumps(rpc.handle(db, data, d.base), default=str))

        db.execute("UPDATE arc_campaign SET desired='paused' WHERE name='first'")
        tool = Tool("go", "1", 3, "d" * 64)
        seed = dict(campaign="first", repository="demo/first", requirements=["go@1"])
        for _ in range(2):
            call("inventory", tools=[asdict(tool)], seeds=[seed])
        job = call("claim")
        self.assertFalse(call("claim"))
        for stage in ("resolving", "building"):
            call("transition", job=job, stage=stage)
        call(
            "transition", job=job, stage="verifying", manifest="c" * 64, checks=["go@1"]
        )
        self.assertEqual(
            db.execute(
                "SELECT desired FROM arc_campaign WHERE name='first'"
            ).fetchone()["desired"],
            "paused",
        )
        pin = d.env.pin(db, "first", d.base, "mastermind")
        body = live_jobs.template(
            d.base.split("@")[0] + "@sha256:" + "c" * 64,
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
        name = body["metadata"]["name"]
        grants = call("grants")
        self.assertIn(name, grants)
        with tempfile.TemporaryDirectory() as temp, patch.dict(
            os.environ, ARC_SUBSCRIPTION_IMAGE=d.base
        ):
            root = Path(temp)
            ns = "arc-controller"
            record = service.receipt(root, ns, "first", job["recipe"])
            record.parent.mkdir(parents=True)
            record.write_text("c" * 64)
            allowed = service.authorized(root, ns, d.base, grants)
            self.assertIn(name, allowed)
            self.assertEqual(service.authorized(root, "other", d.base, grants), {})
            self.assertFalse(rpc.admitted(db, body))
            call("ack", grants=allowed)
            self.assertTrue(rpc.admitted(db, body))
            body["spec"]["template"]["spec"]["containers"][0]["image"] = d.base
            self.assertFalse(rpc.admitted(db, body))
            grants[name]["binding"] = grants[name]["binding"].replace(
                "c" * 64, "a" * 64
            )
            self.assertFalse(service.authorized(root, ns, d.base, grants))

    def test_only_accepted_candidate_changes_the_default(self):
        from test_environment_dispatch import Dispatch
        from arc_lab.controller import project_environment as project

        d = Dispatch("test_queue_and_pins")
        d.setUp()
        self.addCleanup(d.doCleanups)
        d.register("go")
        work = dict(
            campaign="first",
            operation=d.op,
            spec=dict(live=dict(image=d.base), snapshot=dict(files={})),
        )
        changes = {"go.mod": "module example.org/test"}
        db = d.db
        self.assertEqual(project.candidate(db, work, changes, "a" * 40), "requested")
        d.provision(d.q.claim(db, "first", d.base))
        self.assertEqual(project.candidate(db, work, changes, "a" * 40), "ready")
        self.assertEqual(project.candidate(db, work, changes, "b" * 40), "failed")
        self.assertEqual(d.env.active(db, "first")["epoch"], 0)
        with self.assertRaises(ValueError):
            project.accepted(db, "first", d.op, "b" * 40)
        project.accepted(db, "first", d.op, "a" * 40)
        self.assertEqual(d.env.current(db, "first")["inventory"], ["go@1"])

    def test_resolver_permissions_and_campaign_rollback(self):
        from test_environment_dispatch import Dispatch
        from arc_lab.controller import project_environment as project
        from psycopg.types.json import Jsonb

        d = Dispatch("test_queue_and_pins")
        d.setUp()
        self.addCleanup(d.doCleanups)
        db = d.db
        pins = project.requirements(
            {
                "package.json": '{"devDependencies":{"example":"^2.0.0"}}',
                "package-lock.json": '{"packages":{"node_modules/example":{"version":"2.3.4"}}}',
                "requirements.txt": "demo==1.2.0\n-r http://example.invalid",
            },
            [],
        )
        self.assertEqual(pins, ["npm-example@2.3.4", "pip-demo@1.2.0"])
        with self.assertRaisesRegex(ValueError, "hosts"):
            d.env.submit(db, "first", 0, pins, "worker", "test", d.base)
        db.execute(
            "UPDATE arc_campaign SET external_hosts=%s WHERE name='first'",
            (Jsonb(["registry.npmjs.org", "pypi.org", "files.pythonhosted.org"]),),
        )
        old = d.env.submit(db, "first", 0, pins, "worker", "test", d.base)
        d.provision(d.q.claim(db, "first", d.base))
        d.env.submit(db, "first", 1, [d.register("go")], "worker", "add", d.base)
        d.provision(d.q.claim(db, "first", d.base))
        self.assertEqual(len(d.env.current(db, "first")["inventory"]), 3)
        self.assertEqual(d.env.dashboard(db)["first"]["builds"][-1]["previous"], 1)
        data = dict(epoch=2, build=str(old), action="rollback-environment")
        d.env.operator(db, "first", data, d.base)
        self.assertEqual(d.env.current(db, "first")["inventory"], pins)
        with self.assertRaises(ValueError):
            d.env.operator(db, "first", data, d.base)
