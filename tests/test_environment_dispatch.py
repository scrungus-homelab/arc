"""Exercise real MCP admission, scheduling and activation in disposable PostgreSQL."""

import os
import unittest
from uuid import uuid4


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Dispatch(unittest.TestCase):
    base = "registry.lab/arc/subscription@sha256:" + "a" * 64

    def setUp(self):
        from arc_lab.controller import storage, environment_queue, scheduling
        from psycopg.types.json import Jsonb

        from test_environment_state import Generations

        Generations.setUp(self)
        self.q = environment_queue
        self.schedule = scheduling
        db = self.db
        self.op, self.attempt, job = uuid4(), uuid4(), uuid4()
        self.token = "7" * 64
        db.execute(
            "UPDATE arc_campaign SET desired='running',approved=1,run_intent='running' WHERE name='first'"
        )
        db.execute(
            """INSERT INTO arc_work(operation,campaign,generation,spec,state,lane)
                      VALUES (%s,'first',1,%s,'submitted','mastermind')""",
            (
                self.op,
                Jsonb(
                    dict(revision=1, coordination="mcp-v1", live=dict(image=self.base))
                ),
            ),
        )
        db.execute(
            """INSERT INTO arc_turn(operation,role,slot,spec,job_uid,state)
                      VALUES (%s,'mastermind','subscription','{}',%s,'submitted')""",
            (self.op, str(job)),
        )
        db.execute(
            """INSERT INTO arc_workspace(workspace,attempt,operation,role,manifest,
                       claim_uid,output_uid,job_uid,state)
                      VALUES (%s,%s,%s,'mastermind',%s,%s,%s,%s,'consuming')""",
            (
                uuid4(),
                self.attempt,
                self.op,
                storage.store(db, b"test"),
                uuid4(),
                uuid4(),
                job,
            ),
        )
        db.execute(
            """INSERT INTO arc_mcp_turn(attempt,token_hash,expires)
                      VALUES (%s,%s,now()+interval '1 hour')""",
            (self.attempt, storage.digest(self.token.encode())),
        )

    def call(self, tool, **args):
        from arc_lab.controller.mcp.api import call

        return call(self.db, self.token, dict(name=tool, arguments=args))

    def test_research_shell_rechecks_grants(self):
        from unittest.mock import patch
        from arc_lab.controller import agent_env

        values = dict(TEST_KEY="synthetic-value")

        def check(packet, authorized):
            self.assertTrue(authorized())
            self.assertEqual(packet["environment"], values)
            self.assertEqual(packet["image"], self.base)
            return dict(output="synthetic-value", exit_code=0)

        with patch.object(agent_env, "resolve", return_value=values), patch(
            "arc_lab.controller.peer_relay.exchange", side_effect=check
        ) as exchange:
            self.assertIn(
                "withheld",
                self.call("campaign.shell", script="echo $TEST_KEY")["error"],
            )
            self.db.execute("UPDATE arc_campaign SET desired='paused'")
            self.assertIn("error", self.call("campaign.shell", script="pwd"))
            exchange.assert_called_once()

    def register(self, name, version="1"):
        from arc_lab.environment_recipe import Tool

        return self.env.register(self.db, self.base, Tool(name, version, 3, "d" * 64))

    def request(self, *tools, epoch=0, key=None):
        return self.call(
            "environment.request",
            requirements=list(tools),
            epoch=epoch,
            request_id=key or str(uuid4()),
            reason="check",
        )

    def queue(self, title, *tools, priority=10):
        return self.call(
            "investigations.create",
            title=title,
            body="check",
            priority=priority,
            environment_requirements=list(tools),
            request_id=str(uuid4()),
        )["id"]

    def provision(self, job, manifest="5" * 64):
        for stage in ("resolving", "building"):
            self.q.transition(self.db, job, stage)
        return self.q.transition(
            self.db,
            job,
            "verifying",
            manifest=manifest,
            checks=self.env.inventory(job["inputs"]),
        )

    def test_queue_and_pins(self):
        from arc_lab.controller import graph
        from arc_lab.controller.mcp import registry

        db, e = self.db, self.env
        tool = self.register("go")
        self.assertEqual(self.call("environment.search", query="go")["tools"], ["go@1"])
        self.assertEqual(self.call("environment.inspect")["epoch"], 0)
        for role in registry.RESEARCH:
            registry.check(
                role,
                "environment.request",
                dict(epoch=0, reason="test", requirements=[tool], request_id="x"),
            )
        with self.assertRaises(ValueError):
            registry.check("chat", "environment.request", {})
        self.assertIn("error", self.request("https://invalid.example"))
        need = self.queue("requires Go", tool)
        other = self.queue("ready now", priority=0)
        self.assertEqual([x["id"] for x in self.schedule.ready(db, "first")], [other])
        self.assertIsNone(graph.select(db, "first", self.op, need))
        self.assertEqual(graph.select(db, "first", self.op, other)["id"], other)
        self.assertIn("first", self.schedule.waiting_for_dependencies(db))
        old = e.pin(db, "first", self.base, "worker")
        request = self.request(tool, key="retry")
        self.assertEqual(self.request(tool, key="retry"), request)
        self.assertIn("error", self.request("other@1", key="retry"))
        job = self.q.claim(db, "first", self.base)
        self.assertEqual(str(job["build"]), request["build"])
        self.assertIsNone(self.q.claim(db, "first", self.base))
        with self.assertRaises(ValueError):
            e.status(db, "second", job["build"])
        with self.assertRaises(ValueError):
            self.q.transition(db, dict(job, lease=uuid4()), "resolving")
        self.assertEqual(self.provision(job), "ready")
        self.assertEqual(self.schedule.ready(db, "first")[0]["id"], need)
        self.assertTrue(
            self.call("environment.status", build=request["build"])["active"]
        )
        self.assertIn("error", self.request(tool, epoch=0))
        self.assertEqual(
            e.image_for(dict(live={"image": self.base}, environment=old)), self.base
        )
        new = e.pin(db, "first", self.base, "analist")
        self.assertEqual(new["added"], [tool])
        self.assertTrue(
            e.image_for(dict(live={"image": self.base}, environment=new)).endswith(
                "5" * 64
            )
        )
        with self.assertRaises(ValueError):
            e.pin(db, "first", self.base + "0", "worker")
        self.assertEqual(e.current(db, "second")["inventory"], [])

    def test_merge_stale_builds_and_rollback(self):
        a, b = self.register("go"), self.register("node")
        db = self.db
        self.request(a)
        second = self.request(b)
        first = self.q.claim(db, "first", self.base)
        self.provision(first)
        waiting = self.queue("needs node", b)
        merged = self.q.claim(db, "first", self.base)
        self.assertEqual(self.env.inventory(merged["inputs"]), [a, b])
        self.assertEqual(
            self.call("environment.status", build=second["build"])["replacement"],
            str(merged["build"]),
        )
        self.provision(merged, "7" * 64)
        self.assertEqual(self.schedule.ready(db, "first")[0]["id"], waiting)
        self.env.activate(db, "first", 2, first["build"], rollback=True)
        self.assertEqual(self.schedule.ready(db, "first"), [])
        self.assertEqual(self.env.current(db, "first")["inventory"], [a])

    def test_timeout_and_invalid_evidence(self):
        self.request(self.register("go"))
        db = self.db
        job = self.q.claim(db, "first", self.base)
        db.execute("UPDATE arc_environment SET updated=now()-interval '20 minutes'")
        self.assertIsNone(self.q.claim(db, "first", self.base))
        with self.assertRaises(ValueError):
            self.q.transition(db, job, "resolving")
        retry = self.call(
            "environment.retry",
            build=str(job["build"]),
            epoch=0,
            request_id="retry",
            reason="retry",
        )
        self.assertNotEqual(str(job["build"]), retry["build"])
        next_job = self.q.claim(db, "first", self.base)
        for stage in ("resolving", "building"):
            self.q.transition(db, next_job, stage)
        with self.assertRaises(ValueError):
            self.q.transition(db, next_job, "verifying", manifest="c" * 64, checks=[])
        self.assertEqual(self.env.active(db, "first")["epoch"], 0)

    def yield_turn(self):
        from arc_lab.controller import graph, live
        from psycopg.types.json import Jsonb

        db = self.db
        target = self.queue("Develop the service")
        plan = graph.select(db, "first", self.op, target)
        spec = dict(
            revision=1,
            coordination="mcp-v1",
            live=dict(image=self.base, paths=["**"], reserve=10),
            plan=plan,
            environment=self.env.pin(db, "first", self.base, "worker"),
            snapshot=dict(base="b" * 40, main="c" * 40, files={}),
        )
        db.execute(
            "UPDATE arc_work SET spec=%s,lane='worker',reserved_tokens=10",
            (Jsonb(spec),),
        )
        db.execute("UPDATE arc_turn SET role='worker',investigation=%s", (target,))
        parent = uuid4()
        db.execute("UPDATE arc_workspace SET role='worker',parent=attempt")
        db.execute(
            """INSERT INTO arc_workspace(workspace,attempt,operation,role,manifest,state)
                      SELECT %s,%s,operation,'mastermind',manifest,'allocated' FROM arc_workspace
                      WHERE attempt=%s""",
            (uuid4(), parent, self.attempt),
        )
        db.execute(
            "UPDATE arc_workspace SET parent=%s WHERE attempt=%s",
            (parent, self.attempt),
        )
        build = self.request(self.register("go"))["build"]
        args = dict(
            request_id="yield",
            build=build,
            completed="created source",
            resume="test server",
            effects="settled",
        )
        answer = self.call("environment.yield_for_environment", **args)
        self.assertIn("status", answer)
        self.assertEqual(self.call("environment.yield_for_environment", **args), answer)
        self.assertIn(
            "error",
            self.call(
                "environment.yield_for_environment", **dict(args, request_id="again")
            ),
        )
        uid = db.execute(
            "UPDATE arc_workspace SET state='collected',result=manifest WHERE role='worker' RETURNING job_uid::text"
        ).fetchone()["job_uid"]
        w = db.execute("SELECT * FROM arc_work").fetchone()
        c = db.execute("SELECT * FROM arc_campaign WHERE name='first'").fetchone()
        receipt = dict(
            state="finished",
            input_tokens=3,
            output_tokens=1,
            receipt="a" * 64,
            value=dict(report="blocked", changes={"server.go": "package main\n"}),
        )
        for _ in range(2):
            with db.transaction():
                live.Live.settle(
                    object.__new__(live.Live), db, w, c, "worker", uid, receipt
                )
        self.assertEqual(
            db.execute("SELECT spent FROM arc_campaign WHERE name='first'").fetchone()[
                "spent"
            ],
            4,
        )
        self.assertEqual(self.schedule.occupied(db, "first"), [])
        self.assertEqual(self.schedule.ready(db, "first"), [])
        self.assertIsNone(self.schedule.signals(db, c, 0, True))
        self.provision(self.q.claim(db, "first", self.base))
        self.assertEqual(self.schedule.ready(db, "first")[0]["id"], target)
        return target, spec, c

    def resume_turn(self, stale):
        from arc_lab.controller import live, graph
        from psycopg.types.json import Jsonb

        db = self.db
        target, spec, c = self.yield_turn()
        spec.pop("plan")
        if stale:
            spec["snapshot"]["base"] = "d" * 40
        spec["environment"] = self.env.pin(db, "first", self.base, "worker")
        work = db.execute(
            """INSERT INTO arc_work(operation,campaign,generation,spec,state,lane)
             VALUES (%s,'first',2,%s,'reserved','worker') RETURNING *""",
            (uuid4(), Jsonb(spec)),
        ).fetchone()
        with db.transaction():
            live.assign(db, work, c, target)
        self.assertIsNone(graph.select(db, "first", uuid4(), target))
        return db.execute(
            "SELECT * FROM arc_work WHERE operation=%s", (work["operation"],)
        ).fetchone()

    def test_resume_once(self):
        w = self.resume_turn(False)
        self.assertEqual(w["spec"]["continuation"]["operation"], str(self.op))
        self.assertEqual(w["spec"]["workspace"], {"server.go": "package main\n"})
        self.assertEqual(w["reserved_tokens"], 10)

    def test_replan_on_source_change(self):
        w = self.resume_turn(True)
        self.assertEqual(w["state"], "finished")
        self.assertNotIn("workspace", w["spec"])
        self.assertEqual(
            self.db.execute("SELECT status FROM arc_frontier").fetchone()["status"],
            "failed",
        )

    def test_release_change(self):
        db = self.db
        self.request(self.register("go"))
        self.provision(self.q.claim(db, "first", self.base))
        new = self.base.split("@")[0] + "@sha256:" + "b" * 64
        for _ in range(2):
            self.assertFalse(self.env.ensure_base(db, "first", new))
        job = self.q.claim(db, "first", new)
        self.assertEqual(self.env.inventory(job["inputs"]), ["go@1"])
        self.provision(job)
        self.assertTrue(self.env.ensure_base(db, "first", new))
        self.assertIsNone(self.q.claim(db, "first", new))

    def test_discovery_and_wait_status(self):
        from arc_lab.controller.mcp import registry

        result = self.call("tools.search", query="environment.request")
        self.assertIn("schema", result["capabilities"][0])
        self.assertFalse(
            registry.discover("chat", dict(query="environment.request"))["capabilities"]
        )
        self.assertFalse(
            registry.discover("worker", dict(query="goals.review"))["capabilities"]
        )
        self.queue("Build", self.register("go"))
        pending = self.call("investigations.list")["items"][0]
        self.assertTrue(pending["waiting_for_environment"])
        self.assertTrue(pending["environment_build"])
        self.provision(self.q.claim(self.db, "first", self.base))
        self.assertFalse(
            self.call("investigations.list")["items"][0]["waiting_for_environment"]
        )

    def test_catalog_revocation_during_build(self):
        self.request(self.register("go"))
        job = self.q.claim(self.db, "first", self.base)
        self.db.execute("UPDATE arc_environment_tool SET enabled=false")
        self.assertEqual(self.provision(job), "failed")
        self.assertEqual(self.env.current(self.db, "first")["epoch"], 0)

    def test_pin_rejects_corrupt_proof(self):
        self.request(self.register("go"))
        self.provision(self.q.claim(self.db, "first", self.base))
        self.db.execute("UPDATE arc_environment_plan SET inventory='[]'")
        self.assertFalse(self.env.ensure_base(self.db, "first", self.base))
        with self.assertRaises(ValueError):
            self.env.pin(self.db, "first", self.base, "worker")

    def test_retry_limit(self):
        tool = self.register("go")
        for _ in range(3):
            self.request(tool)
            job = self.q.claim(self.db, "first", self.base)
            self.q.transition(self.db, job, "resolving", failure="fetch")
        self.assertIn("error", self.request(tool))
        self.assertIsNone(self.q.claim(self.db, "first", self.base))

    def test_pinned_client_needs_no_campaign_registry_permissions(self):
        with self.assertRaisesRegex(self.env.ToolRequestError, "Unknown or duplicate"):
            self.env.resolve(self.db, [], ["missing-client"])
        build = self.env.submit(self.db, "first", 0, ["pip-testclient@1.0"], "chat", "test", self.base)
        self.assertTrue(build)
        self.assertEqual(self.db.execute("SELECT external_hosts FROM arc_campaign WHERE name='first'").fetchone()["external_hosts"], [])

    def test_role_discovery_after_activation(self):
        name = self.register("go")
        self.assertEqual(
            self.call("tools.search", query=name)["capabilities"][0]["availability"],
            "provisionable",
        )
        self.assertEqual(
            self.env.discover(self.db, "first", "chat_knowledge", dict(query=name))["capabilities"][0]["availability"],
            "provisionable",
        )
        self.assertEqual(
            self.env.discover(self.db, "first", "chat", dict(query=name))[
                "capabilities"
            ][0]["availability"],
            "restricted",
        )
        self.assertEqual(
            self.env.discover(self.db, "first", "chat_draft", dict(query=name))[
                "capabilities"
            ],
            [],
        )
        self.request(name)
        self.provision(self.q.claim(self.db, "first", self.base))
        self.assertEqual(
            self.call("tools.search", query=name)["capabilities"][0]["availability"],
            "installed",
        )

    def test_concurrent_upgrade_conflict(self):
        first = self.register("go")
        second = self.register("go", "2")
        self.request(first)
        stale = self.request(second)
        self.provision(self.q.claim(self.db, "first", self.base))
        self.assertIsNone(self.q.claim(self.db, "first", self.base))
        self.assertEqual(
            self.env.status(self.db, "first", stale["build"])["failure"], "denied"
        )
        self.assertEqual(self.env.current(self.db, "first")["inventory"], [first])

    def test_dashboard(self):
        db = self.db
        self.assertEqual(self.env.dashboard(db), {})
        self.queue("Check", self.register("go"))
        job = self.q.claim(db, "first", self.base)
        summary = self.env.dashboard(db)
        self.assertEqual(list(summary), ["first"])
        self.assertEqual(summary["first"]["waiting"], 1)
        self.assertEqual(summary["first"]["builds"][0]["state"], "resolving")
        self.provision(job)
        self.assertEqual(self.env.dashboard(db)["first"]["waiting"], 0)
        self.assertEqual(self.env.dashboard(db)["first"]["inventory"], ["go@1"])

    def test_chat_catalog(self):
        from arc_lab.controller.mcp import registry

        for profile in ("chat_knowledge", "chat", "chat_draft"):
            self.assertFalse(
                registry.check(profile, "tools.search", {"query": "tools"})
            )
            with self.assertRaises(ValueError):
                registry.check(profile, "environment.yield_for_environment", {})
            names = {t["name"] for t in registry.catalog(profile)}
            self.assertEqual("environment.request" in names, profile == "chat_knowledge")
            self.assertEqual("campaign.shell" in names, profile != "chat_draft")

    def test_browser_denial_does_not_publish(self):
        import tempfile
        from unittest.mock import patch, Mock
        from runner.environment import provision

        self.request(self.register("obscura"))
        publish = Mock()
        with tempfile.TemporaryDirectory() as root:
            from pathlib import Path

            Path(root, "d" * 64).write_bytes(b"xxx")
            with patch.object(provision, "compose") as compose, patch.object(
                provision, "probe", return_value="obscura 1"
            ), patch.object(
                provision, "verify_preview", side_effect=provision.LoopbackDenied
            ):
                self.assertEqual(
                    provision.run_one(self.db, "first", self.base, root, publish),
                    "failed",
                )
                compose.assert_called_once()
        publish.assert_not_called()
        self.assertEqual(self.env.active(self.db, "first")["epoch"], 0)
        self.assertIn(
            "local previews",
            self.env.dashboard(self.db)["first"]["builds"][0]["remedy"],
        )

    def test_no_new_build_when_suspended(self):
        self.request(self.register("go"))
        db = self.db
        db.execute("UPDATE arc_campaign SET identity_hold=true WHERE name='first'")
        self.assertIsNone(self.q.claim(db, "first", self.base))
        db.execute("UPDATE arc_campaign SET identity_hold=false, desired='paused' WHERE name='first'")
        self.assertIsNone(self.q.claim(db, "first", self.base))
        db.execute("UPDATE arc_campaign SET desired='running' WHERE name='first'")
        self.assertIsNotNone(self.q.claim(db, "first", self.base))

    def test_upgrade_from_model_profiles(self):
        from unittest.mock import patch
        from arc_lab.controller import storage

        db = self.db
        with db.transaction():
            schema = "prior_" + uuid4().hex
            db.execute("CREATE SCHEMA " + schema)
            db.execute("SET LOCAL search_path TO " + schema)
            with patch.object(storage, "MIGRATIONS", storage.MIGRATIONS[:5]):
                storage.migrate(db)
            db.execute("""INSERT INTO arc_campaign(name,repository,package,mode,desired,activity,config,budget,spent)
                          VALUES ('existing','demo/old','','subscription','paused','paused','{}',100,42)""")
            db.execute(
                """INSERT INTO arc_catalog(image, operation, efforts)
                   VALUES ('fixture',%s,'{"fixture":["medium"]}')""",
                (uuid4(),),
            )
            before = db.execute("SELECT * FROM arc_campaign").fetchone()
            storage.migrate(db)
            storage.migrate(db)
            self.assertEqual(db.execute("SELECT * FROM arc_campaign").fetchone(), before)
            self.assertEqual(self.env.current(db, "existing")["epoch"], 0)
            self.assertEqual(
                db.execute("SELECT efforts FROM arc_catalog").fetchone()["efforts"],
                {"fixture": ["medium"]},
            )
            self.assertEqual(self.env.dashboard(db), {})
            db.execute("DROP SCHEMA " + schema + " CASCADE")
