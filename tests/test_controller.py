"""Set ARC_TEST_POSTGRES=1 with libpq pointing at a disposable database."""

import os
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path


class Jobs:
    identity = {"image": "synthetic"}

    def __init__(self):
        self.sent = []
        self.outcome = "submitted"

    def submit(self, spec):
        self.sent.append(spec)

    def observe(self, spec):
        from arc_lab.controller.storage import digest, encode

        return self.outcome, dict(
            spec=digest(encode(spec)), operation=spec["operation"]
        )


@unittest.skipUnless(
    os.environ.get("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Controller(unittest.TestCase):
    def setUp(self):
        from arc_lab.controller import control, storage

        self.control = control
        self.schema = "test_" + uuid.uuid4().hex
        admin = storage.connect()
        self.addCleanup(admin.close)
        admin.execute("CREATE SCHEMA " + self.schema)
        self.addCleanup(admin.execute, "DROP SCHEMA " + self.schema + " CASCADE")
        self.db = self.connection()
        storage.migrate(self.db)
        storage.migrate(self.db)
        self.jobs = Jobs()
        self.leader = control.Coordinator(self.db, "A", self.jobs)

    def connection(self):
        from arc_lab.controller.storage import connect

        db = connect()
        self.addCleanup(db.close)
        db.execute("SET search_path TO " + self.schema)
        return db

    def test_retired_import_queue(self):
        from arc_lab.controller import storage

        lookup = "SELECT to_regclass('arc_dataset_job') AS queue"
        self.assertIsNone(self.db.execute(lookup).fetchone()["queue"])
        self.db.execute("CREATE TABLE arc_dataset_job (request uuid)")
        for populated in (False, True):
            self.db.execute("DELETE FROM arc_schema_migration WHERE version > 9")
            if populated:
                self.db.execute("CREATE TABLE arc_dataset_job (request uuid)")
                self.db.execute("INSERT INTO arc_dataset_job VALUES (gen_random_uuid())")
            storage.migrate(self.db)
            storage.migrate(self.db)
            self.assertEqual(bool(self.db.execute(lookup).fetchone()["queue"]), populated)

    def test_upgrade_from_deployed_and_preview_version_ten(self):
        from arc_lab.controller import storage

        for preview in (False, True):
            with self.subTest(preview=preview):
                self.db.execute("DELETE FROM arc_schema_migration WHERE version>10")
                if preview:
                    self.db.execute("CREATE TABLE arc_dataset_job (request uuid)")
                else:
                    self.db.execute("ALTER TABLE arc_work DROP COLUMN admission")
                storage.migrate(self.db)
                storage.migrate(self.db)
                self.db.execute("SELECT admission FROM arc_work LIMIT 0")
                self.assertIsNone(self.db.execute("SELECT to_regclass('arc_dataset_job') AS t").fetchone()["t"])

    def test_upgrade_from_chat_or_admission_at_version_eleven(self):
        from arc_lab.controller import storage

        for preview in (False, True):
            with self.subTest(preview=preview):
                self.db.execute("DELETE FROM arc_schema_migration WHERE version>11")
                if preview:
                    self.db.execute("ALTER TABLE arc_message DROP COLUMN attachments, DROP COLUMN reply_to")
                    self.db.execute("DROP TABLE arc_chat_file")
                else:
                    self.db.execute("ALTER TABLE arc_work DROP COLUMN admission")
                storage.migrate(self.db)
                self.db.execute("SELECT admission FROM arc_work LIMIT 0")
                self.db.execute("SELECT attachments,reply_to FROM arc_message LIMIT 0")
                self.db.execute("SELECT request FROM arc_chat_file LIMIT 0")

    def test_migration_retries_interrupted_step_once_across_concurrent_starts(self):
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import patch
        from arc_lab.controller import storage

        def upgrade(db):
            db.execute("CREATE TABLE arc_upgrade_test(id int)")

        def interrupted(db):
            upgrade(db)
            raise RuntimeError("interrupted")

        steps = storage.MIGRATIONS
        with patch.object(storage, "MIGRATIONS", (*steps, interrupted)):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                storage.migrate(self.db)
        self.assertIsNone(
            self.db.execute("SELECT to_regclass('arc_upgrade_test') AS t").fetchone()[
                "t"
            ]
        )
        other = self.connection()
        with patch.object(storage, "MIGRATIONS", (*steps, upgrade)):
            with ThreadPoolExecutor(2) as pool:
                list(pool.map(storage.migrate, (self.db, other), timeout=10))
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) AS n FROM arc_schema_migration"
            ).fetchone()["n"],
            len(steps) + 1,
        )

    def change(self, action, name="demo", **params):
        data = dict(
            action=action,
            name=name,
            request=str(uuid.uuid4()),
            repository="owner/" + name,
            mode="fixture",
            model="fixture",
            objective="test",
            budget=10,
        )
        return self.control.change(self.db, {**data, **params}, "test", True)

    def enable(self, name="demo"):
        self.change("create", name, turns=2)
        self.change("approve", name, revision=1)

    def test_mission_upgrade_preserves_authority_and_queue(self):
        from unittest.mock import patch
        from psycopg.types.json import Jsonb
        from arc_lab.controller import agenda, graph, storage

        db = self.db
        with db.transaction():
            schema = "old_" + uuid.uuid4().hex
            db.execute("CREATE SCHEMA " + schema)
            db.execute("SET LOCAL search_path TO " + schema)
            with patch.object(storage, "MIGRATIONS", storage.MIGRATIONS[:7]):
                storage.migrate(db)
            mission = "  Fix blank input.\nRetain whitespace. "
            config = dict(objective=mission, model="fixture")
            for name, desired, activity, spent in (
                ("draft", "paused", "paused", 0),
                ("fixed", "paused", "completed", 4),
                ("uncertain", "paused", "completed", 2),
                ("empty", "paused", "completed", 100),
                ("running", "running", "queued", 20),
                ("paused", "paused", "paused", 11),
                ("stopped", "stopped", "stopped", 3),
            ):
                db.execute(
                    """INSERT INTO arc_campaign(name,repository,package,mode,config,
                       desired,activity,run_intent,approved,approval_binding,budget,spent)
                       VALUES (%s,%s,'','subscription',%s,%s,%s,%s,1,%s,100,%s)""",
                    (
                        name,
                        "demo/" + name,
                        Jsonb({} if name == "draft" else config),
                        desired,
                        activity,
                        desired,
                        storage.approval_digest(config),
                        spent,
                    ),
                )
            db.execute(
                "INSERT INTO arc_cursor(campaign,approval,concluded) VALUES ('fixed',1,true)"
            )
            conclusion = graph.node(
                db, "fixed", "conclusion", "Done", "Fixed", author="mastermind"
            )
            task = graph.node(
                db, "running", "investigation", "Example", "Test", author="operator"
            )
            db.execute(
                """INSERT INTO arc_frontier(campaign,id,status,priority,reason,fingerprint)
                       VALUES ('running',%s,'queued',1,'example','test')""",
                (task,),
            )
            before = db.execute("SELECT * FROM arc_campaign ORDER BY name").fetchall()
            storage.migrate(db)
            storage.migrate(db)
            self.assertEqual(
                db.execute("SELECT * FROM arc_campaign ORDER BY name").fetchall(),
                before,
            )
            self.assertEqual(db.execute("SELECT * FROM arc_work").fetchall(), [])
            self.assertIsNone(agenda.read(db, "draft"))
            for name, legacy in (
                ("fixed", "conclusion"),
                ("uncertain", "ambiguous"),
                ("empty", "budget"),
                ("running", "mission"),
                ("paused", "mission"),
                ("stopped", "mission"),
            ):
                result = agenda.read(db, name)
                self.assertEqual(result["legacy"], legacy)
                self.assertEqual([g["title"] for g in result["goals"]], [mission])
                self.assertEqual([h["actor"] for h in result["history"]], ["migration"])
            self.assertEqual(agenda.read(db, "fixed")["conclusion"], conclusion)
            self.assertEqual(
                db.execute("SELECT id,status,goal FROM arc_frontier").fetchall(),
                [dict(id=task, status="queued", goal=1)],
            )
            db.execute("DROP SCHEMA " + schema + " CASCADE")

    def test_offline_grant_import(self):
        from tools.import_campaign_grants import migrate
        from arc_lab.controller.storage import digest, encode

        repo = "owner/demo"
        project = dict(repository=repo, id="77", owner=9, installation=8)
        policy = dict(repository=repo, package="a"*40, base="b"*40, paths=["src/"],
                      budget=80, objective="init", model="demo", transport="mounted-v1",
                      evaluator="registry.lab/arc/evaluator@sha256:"+"f"*64)
        self.db.execute("""INSERT INTO arc_campaign (name,repository,package,mode,activity,budget,spent,config)
                           VALUES ('demo',%s,%s,'subscription','paused',7,4,'{}')""", (repo, policy["package"]))
        self.db.execute("""INSERT INTO arc_chat(id,audience,campaign,repository,binding,revision)
                           VALUES (%s,'user','demo',%s,'demo',%s)""", (uuid.uuid4(),repo,policy["package"]))
        raw = encode(dict(demo=policy))
        args = (self.db, raw, digest(raw), dict(demo=project))
        def row():
            return self.db.execute("SELECT * FROM arc_campaign").fetchone()
        original = row()
        with self.assertRaisesRegex(ValueError, "digest"):
            migrate(self.db, raw, "0"*64, args[-1], apply=True)
        self.assertEqual(migrate(*args), 1)
        self.assertEqual(row(), original)
        self.db.execute("UPDATE arc_campaign SET run_intent='running'")
        with self.assertRaisesRegex(ValueError, "drain"):
            migrate(*args, apply=True)
        self.db.execute("UPDATE arc_campaign SET run_intent='paused'")
        self.assertEqual(migrate(*args, apply=True), 1)
        self.assertEqual(migrate(*args, apply=True), 0)
        result = row()
        self.assertEqual(self.db.execute("SELECT project FROM arc_chat").fetchone()["project"], result["github_project"])
        grant = result.pop("evaluator_grant")
        self.assertEqual(grant["base"], policy["base"])
        self.assertEqual(grant["paths"], ["src/"])
        self.assertNotIn("budget", grant)
        self.assertEqual(result.pop("github_project"), dict(project, owner="9", installation="8", head=policy["package"]))
        original.pop("github_project")
        original.pop("evaluator_grant", None)
        self.assertEqual(result, original)
        with self.assertRaisesRegex(ValueError, "changed binding"):
            migrate(*args[:3], dict(demo=dict(project, id="11")), apply=True)

    def test_campaign_policy_parity_after_import_and_upgrade(self):
        from arc_lab.controller import execution, live, storage
        from arc_lab.controller.mcp import registry
        from tools.import_campaign_grants import convert
        from psycopg.types.json import Jsonb
        from unittest.mock import patch

        repo, pin = "owner/demo", "a" * 40
        project = dict(id="9", owner="8", installation="7", repository=repo, head=pin)
        config = dict(model="demo", objective="Review", resources={"cpu_milli": 250})
        grant = dict(
            repository=repo,
            package=pin,
            base=pin,
            paths=["src/"],
            evaluator="registry.lab/arc/evaluator@sha256:" + "b" * 64,
        )
        snapshot = dict(
            grant, **config, turns=2, transport="mounted-v1", overlap_evaluation=False
        )
        snapshot["resources"] = {"cpu_milli": 500}
        old = dict(
            grant,
            repository_id=project["id"],
            resources=snapshot["resources"],
            overlap_evaluation=False,
        )
        self.db.execute("DELETE FROM arc_schema_migration WHERE version>=7")
        self.db.execute(
            """INSERT INTO arc_campaign
            (name,repository,package,mode,config,budget,spent,github_project,evaluator_grant,approved)
            VALUES ('demo',%s,%s,'subscription',%s,500,15,%s,%s,1)""",
            (repo, pin, Jsonb(config), Jsonb(project), Jsonb(old)),
        )
        self.db.execute(
            """INSERT INTO arc_campaign
            (name,repository,package,mode,config,budget,spent,desired,activity,run_intent,approved)
            VALUES ('closed','owner/closed',%s,'subscription',%s,500,0,'stopped','stopped','stopped',1)""",
            (pin, Jsonb(config)),
        )
        storage.migrate(self.db)
        storage.migrate(self.db)
        closed = self.db.execute(
            "SELECT desired,activity,run_intent FROM arc_campaign WHERE name='closed'"
        ).fetchone()
        self.assertEqual(set(closed.values()), {"stopped"})
        upgraded = self.db.execute(
            "SELECT * FROM arc_campaign WHERE name='demo'"
        ).fetchone()
        self.assertEqual(
            (upgraded["desired"], upgraded["approved"], upgraded["spent"]),
            ("paused", None, 15),
        )
        self.assertNotIn("overlap_evaluation", upgraded["evaluator_grant"])
        self.assertFalse(self.db.execute("SELECT 1 FROM arc_work").fetchone())
        binding, imported = convert(upgraded, snapshot, project)
        self.assertNotIn("overlap_evaluation", imported)
        fresh = dict(
            grant, repository_id=project["id"], resources=snapshot["resources"]
        )
        with (
            patch.dict(
                os.environ,
                ARC_SUBSCRIPTION_IMAGE="registry.lab/arc/subscription@sha256:"
                + "f" * 64,
                ARC_CHECKS_IMAGE=grant["evaluator"],
            ),
            patch.object(live, "app_id", return_value=True),
        ):
            expected = live.policy(dict(upgraded, evaluator_grant=fresh))
            with patch.dict(os.environ, ARC_CHECKS_IMAGE=""):
                self.assertIn(
                    "checks evaluator image", live.admission(upgraded)[1]["issues"][0]
                )
            with patch.dict(
                os.environ,
                ARC_CHECKS_IMAGE="registry.lab/arc/evaluator@sha256:" + "c" * 64,
            ):
                self.assertNotEqual(
                    storage.approval_digest(live.policy(upgraded)),
                    storage.approval_digest(expected),
                )
            for row in (
                upgraded,
                dict(upgraded, evaluator_grant=imported, github_project=binding),
            ):
                effective, admission = live.admission(row)
                self.assertTrue(admission["eligible"])
                self.assertEqual(effective, expected)
                self.assertEqual(
                    storage.approval_digest(expected),
                    storage.approval_digest(effective),
                )
                visible = execution.summary(row)
                self.assertEqual(visible["policy_version"], 1)
                self.assertEqual(visible["resources"]["cpu_milli"], 250)
                self.assertNotIn("guidance", visible)
                self.assertFalse(live.admission(dict(row, budget=15))[1]["eligible"])
                self.assertIn(
                    "Configure", live.admission(dict(row, config={}))[1]["issues"][0]
                )
                for role in registry.RESEARCH:
                    profile = registry.profile(
                        "worker" if role == "analist" else role,
                        dict(live=effective, methodology=role),
                    )
                    self.assertEqual(profile, role)
                    self.assertIn(
                        "evaluators.inspect",
                        {t["name"] for t in registry.catalog(profile)},
                    )

    def test_account_switch_requires_new_start(self):
        from arc_lab.controller import incidents
        self.enable()
        self.db.execute("UPDATE arc_campaign SET mode='subscription'")
        incidents.watch(self.leader,"connected",subject="profile-a")
        incidents.watch(self.leader,"disconnected")
        incidents.watch(self.leader,"connected",subject="profile-a")
        self.assertEqual(self.db.execute("SELECT desired FROM arc_campaign").fetchone()["desired"],"running")
        incidents.watch(self.leader,"connected",subject="profile-b")
        self.assertIsNone(self.leader.reserve())
        self.assertTrue(self.db.execute("SELECT identity_hold FROM arc_campaign").fetchone()["identity_hold"])
        self.change("stop",revision=3)
        incidents.watch(self.leader,"connected",subject="profile-a")
        self.assertIsNone(self.leader.reserve())
        self.assertEqual(self.db.execute("SELECT run_intent FROM arc_campaign").fetchone()["run_intent"],"stopped")

    def test_recovery_outbox(self):
        from arc_lab.controller import alerts, incidents
        from unittest.mock import patch
        from datetime import timedelta
        stack="u"+"a"*19
        self.enterContext(patch.dict(os.environ,ARC_GIT_STACK=stack,ARC_ALERT_PULL="0"))
        for name in ("privateone","privatetwo"):
            self.enable(name)
            self.db.execute("UPDATE arc_campaign SET mode='subscription', github_project='{}' WHERE name=%s",(name,))
        now=self.db.execute("SELECT now() t").fetchone()["t"]
        incidents.watch(self.leader,"checking",now)
        self.assertFalse(self.db.execute("SELECT 1 FROM arc_alert").fetchone())
        old=self.leader
        self.leader=self.control.Coordinator(self.db,"new",self.jobs)
        with self.assertRaises(RuntimeError):
            incidents.watch(old,"connected")
        for minutes in (31,32):
            incidents.watch(self.leader,"checking",now+timedelta(minutes=minutes))
        with self.assertRaises(PermissionError):
            alerts.claim(self.db,stack,"admin")
        os.environ["ARC_ALERT_PULL"]="admin"
        with self.assertRaises(PermissionError):
            alerts.claim(self.db,stack,"owner")
        os.environ["ARC_ALERT_PULL"]="both"
        with self.assertRaises(PermissionError):
            alerts.claim(self.db,"u"+"b"*19,"admin")
        self.assertIsNone(alerts.claim(self.db,stack,"owner"))
        batch=alerts.claim(self.db,stack,"admin")
        self.assertEqual(len(batch["incidents"]),2)
        self.assertNotIn("private",str(batch))
        self.assertIsNone(alerts.claim(self.db,stack,"admin"))
        alerts.acknowledge(self.db,stack,"admin",batch["batch"],False)
        self.assertIsNone(alerts.claim(self.db,stack,"admin"))
        self.db.execute("UPDATE arc_alert SET due=now()")
        batch=alerts.claim(self.db,stack,"admin")
        self.db.execute("UPDATE arc_alert SET due=now()")
        replay=alerts.claim(self.db,stack,"admin")
        self.assertEqual(replay["batch"],batch["batch"])
        self.assertCountEqual(replay["incidents"],batch["incidents"])
        incidents.watch(self.leader,"connected",now+timedelta(minutes=33))
        alerts.acknowledge(self.db,stack,"admin",batch["batch"],True)
        cleared=alerts.claim(self.db,stack,"admin")
        self.assertEqual(cleared["transition"],"cleared")
        self.assertCountEqual(cleared["incidents"],batch["incidents"])
        self.assertIsNone(alerts.claim(self.db,stack,"admin"))

    def test_personal_queue(self):
        from unittest.mock import patch
        from arc_lab.controller import evolution, server
        import hashlib
        project = dict(repository="Owner/test",owner="1",installation="2",id="3",head="")
        def change(action,name,revision):
            return self.control.change(self.db,dict(action=action,name=name,repository="Owner/test",
                objective="test",model="subscription-default",budget=50000,
                checks=[dict(path="a", test="equals",value="ok")],revision=revision,
                request=str(uuid.uuid4()),mode="subscription",github_id="3"),"test",
                project=project if action=="create" else None)
        image="registry.lab/arc/{}@sha256:"+"b"*64
        with patch.dict(os.environ,ARC_DEVICE_LOGIN="1",ARC_GIT_STACK="u"+"a"*19,
                ARC_GIT_CA="ca",ARC_UPSTREAM="x"*32,ARC_GIT_PROJECTS="{}",ARC_REPOSITORIES="{}",
                ARC_CHECKS_IMAGE=image.format("evaluator"),ARC_TRANSFER_IMAGE=image.format("transfer"),
                ARC_SUBSCRIPTION_IMAGE=image.format("subscription")),patch(
                "arc_lab.controller.resources.check_quota"):
            server.validate_runtime()
            for name in ("alpha","beta"):
                change("create",name,0)
                change("configure",name,1)
                started = change("approve",name,2)
            self.assertEqual(started["activity"],"queued")
            from arc_lab.controller import incidents
            incidents.watch(self.leader,"disconnected")
            incidents.watch(self.leader,"disconnected")
            beta=self.control.campaigns(self.db)[1]["recovery"]
            self.assertEqual(beta["state"],"needs attention")
            self.assertEqual({i["cause"] for i in beta["incidents"]},{"login","queue"})
            self.assertEqual(self.db.execute("SELECT count(*) n FROM arc_alert").fetchone()["n"],2)
            incidents.watch(self.leader,"connected")
            self.assertEqual(self.control.campaigns(self.db)[1]["recovery"]["state"],"waiting")
            self.jobs.live=True
            self.leader.promote()
            self.assertEqual(self.control.campaigns(self.db)[1]["activity"],"queued")
            for name in ("gamma","delta"):
                change("create",name,0)
                change("configure",name,1)
                self.assertEqual(change("approve",name,2)["activity"],"queued")
            change("pause","gamma",3)
            change("pause","alpha",3)
            self.leader.reserve()
            row=self.db.execute("SELECT * FROM arc_campaign WHERE name='beta'").fetchone()
            self.assertEqual(row["desired"],"running")
            spec=self.db.execute("SELECT spec FROM arc_work WHERE campaign='beta'").fetchone()["spec"]
            self.assertEqual(spec["turn_reserve"],25000)
            self.assertEqual(self.db.execute("SELECT name FROM arc_campaign WHERE activity='queued'").fetchall(),[{"name":"delta"}])
            self.assertEqual(self.db.execute("SELECT run_intent FROM arc_campaign WHERE name='gamma'").fetchone()["run_intent"],"paused")
            self.assertTrue(evolution.current(row,spec))

    def test_model_selection_at_campaign_creation(self):
        for index, settings in enumerate(
            (
                dict(effort="high"),
                dict(
                    agent_models={
                        "mastermind": dict(model="planner", effort="high"),
                        "worker": dict(model="worker", effort="low"),
                        "analist": dict(model="critic", effort="medium"),
                    }
                ),
            )
        ):
            name = "test" + str(index)
            project = dict(
                repository="owner/" + name,
                owner="1",
                installation="2",
                id=str(index + 3),
                head="a" * 40,
            )
            data = dict(
                action="create",
                name=name,
                repository=project["repository"],
                objective="Test",
                model="planner",
                budget=1000,
                request=str(uuid.uuid4()),
                mode="subscription",
                github_id=project["id"],
                **settings,
            )
            self.control.change(self.db, data, "test", project=project)
            row = next(r for r in self.control.campaigns(self.db) if r["name"] == name)
            self.assertEqual(row["desired"], "paused")
            profiles = row["execution_policy"]["agent_models"]
            self.assertEqual(
                profiles,
                settings.get(
                    "agent_models",
                    {
                        role: dict(model="planner", effort="high")
                        for role in ("mastermind", "worker", "analist")
                    },
                ),
            )

    def test_verified_github_create(self):
        project = dict(repository="Owner/test",owner="1",installation="2",id="3",head="a"*40)
        data = dict(action="create", name="test", repository=project["repository"],
                    objective="test", model="subscription-default",budget=10,
                    request=str(uuid.uuid4()), mode="subscription", github_id="3")
        with self.assertRaises(ValueError):
            self.control.change(self.db,dict(data,project=project),"test")
        for bad in (dict(id="4"),dict(repository="x/y"),dict(head="invalid")):
            with self.assertRaises(ValueError):
                self.control.change(self.db,data,"test",project=dict(project,**bad))
        self.control.change(self.db,data,"test",project=project)
        row = self.control.campaigns(self.db)[0]
        self.assertEqual((row["desired"], row["package"], row["github_project"]),
                         ("paused",project["head"],project))
        self.assertFalse(row["eligible"])
        self.assertEqual(row["execution_policy"]["base"], project["head"])
        self.assertIsNone(row["execution_policy"]["evaluator"])
        self.assertEqual(row["execution_policy"]["branch"], "arc/research")
        edit = self.control.change(self.db, dict(name="test", action="configure",
            revision=1, request=str(uuid.uuid4()), objective="Updated", model="demo",
            execution_policy={"paths":[".github/"]}), "test")
        self.assertEqual(edit["execution_policy"]["objective"], "Updated")
        self.assertEqual(edit["execution_policy"]["paths"], ["**"])
        update = self.control.change(self.db, dict(name="test", action="budget",
            revision=2, request=str(uuid.uuid4()), budget=400000), "test")
        self.assertEqual(update["execution_policy"]["budget"], 400000)
        self.assertEqual(update["execution_policy"]["model"], "demo")

        empty = dict(project, head="", id="4", repository="Owner/fresh")
        self.control.change(self.db,dict(data,name="fresh",repository=empty["repository"],github_id="4",request=str(uuid.uuid4())), "test", project=empty)
        new = self.control.campaigns(self.db)[0]
        self.assertEqual(new["github_project"]["head"], "")
        self.assertNotIn("commit", str(new["admission"]["issues"]))
        self.assertIn("evaluator", str(new["admission"]["issues"]))

    def test_control_replay(self):
        request=str(uuid.uuid4())
        row=self.change("create",request=request)
        self.change("budget",revision=1,budget=20)
        self.assertEqual(row,self.change("create",request=request))
        with self.assertRaisesRegex(ValueError,"request already used"):
            self.change("create",request=request,budget=40)
        current=self.control.campaigns(self.db)[0]
        self.assertEqual(current["budget"],20)
        self.assertEqual(current["revision"],2)
        self.assertEqual(self.db.execute("SELECT count(*) n FROM arc_audit").fetchone()["n"],2)

    def test_workspace_recovery(self):
        import time
        from arc_lab.controller import handoff as h

        self.enable()
        op = str(self.leader.reserve())
        self.assertIsNone(h.recover(self.db, op, "mastermind"))
        parent = None
        for role in ("mastermind", "worker", "grade"):
            identity = dict(
                operation=op, campaign="demo", role=role, parent=parent,
                attempt=str(uuid.uuid4()), workspace=str(uuid.uuid4()),
                base="1"*40, main="2"*40, package="3"*40,
                image="example.invalid/role@sha256:" + "4"*64,
                expires=int(time.time())+600, limit=200000,
            )
            files = {"request.json": b"{}", "source/test": b"a"*100000,
                     "artifacts/blob": bytes(range(256))}
            key = h.allocate(self.db, identity, files)
            self.assertEqual(h.allocate(self.db, identity, files), key)
            with self.assertRaises(ValueError):
                h.allocate(self.db, dict(identity, attempt=str(uuid.uuid4())), files)
            claim, output, job = (str(uuid.uuid4()) for _ in range(3))
            with self.assertRaises(ValueError):
                h.advance(self.db, op, role, key, "sealed", claim, output)
            for state in ("preparing", "sealed"):
                h.advance(self.db, op, role, key, state, claim, output)
            self.db.close()
            self.db = self.connection()
            row, _, restored, result = h.recover(self.db, op, role)
            self.assertEqual((row["state"], restored, result), ("sealed", files, None))
            with self.assertRaises(ValueError):
                h.advance(self.db, op, role, key, "consuming", job, claim, output)
            with self.assertRaises(ValueError):
                h.advance(self.db, op, role, key, "consuming", claim, job, output)
            h.advance(self.db, op, role, key, "consuming", claim, output, job)
            with self.assertRaises(ValueError):
                h.advance(self.db, op, role, key, "collected", claim, output, claim, b"wrong")
            for _ in range(2):
                h.advance(self.db, op, role, key, "collected", claim, output, job, b"receipt")
            with self.assertRaises(ValueError):
                h.advance(self.db, op, role, key, "collected", claim, output, job, b"changed")
            parent = identity["attempt"]
        for role in ("grade", "worker", "mastermind"):
            row, _, _, result = h.recover(self.db, op, role)
            self.assertEqual(result, b"receipt")
            for state in ("cleaning", "removed"):
                h.advance(self.db, op, role, row["manifest"], state,
                          str(row["claim_uid"]), str(row["output_uid"]), str(row["job_uid"]))
        count = self.db.execute("SELECT count(*) n FROM arc_workspace_event").fetchone()
        self.assertEqual(count["n"], 21)
        self.db.execute("UPDATE arc_artifact SET data='bad' WHERE digest=%s", (key,))
        with self.assertRaises(ValueError):
            h.recover(self.db, op, "grade")

    def test_upgrade_and_idempotent_completion(self):
        self.enable()
        op = self.leader.reserve()
        self.leader.reconcile(op)
        with self.assertRaises(RuntimeError):
            self.control.Coordinator(self.connection(), "B", self.jobs)
        self.db.close()
        self.db = self.connection()
        new = self.control.Coordinator(self.db, "B", self.jobs)
        self.jobs.outcome = "finished"
        new.reconcile(op)
        new.reconcile(op)
        self.assertEqual(len(self.jobs.sent), 1)
        self.assertEqual(self.control.campaigns(self.db)[0]["spent"], 1)
        new.reconcile(new.reserve())
        self.assertEqual([s["framework"] for s in self.jobs.sent], ["A", "B"])
        self.assertEqual(self.control.campaigns(self.db)[0]["spent"], 2)
        self.assertIsNotNone(new.reserve())

    def test_replacement_job_cannot_settle_a_reservation(self):
        self.enable()
        op = self.leader.reserve()
        self.jobs.submit = lambda spec: "first"
        self.jobs.observe = lambda spec: ("submitted", {"job_uid": "first"})
        self.leader.reconcile(op)
        self.jobs.observe = lambda spec: ("finished", {"job_uid": "replacement"})
        self.leader.reconcile(op)
        row = self.db.execute("SELECT state,job_uid FROM arc_work").fetchone()
        self.assertEqual(row, {"state":"unknown", "job_uid":"first"})
        self.assertEqual(self.control.campaigns(self.db)[0]["spent"], 0)

    def test_unknown_blocks_only_one_campaign(self):
        self.enable()
        self.enable("other")
        op = self.leader.reserve()
        self.jobs.outcome = "unknown"
        self.leader.reconcile(op)
        self.leader.reconcile(op)
        self.assertTrue(self.control.campaigns(self.db)[0]["blockers"])
        self.assertIsNotNone(self.leader.reserve())
        self.assertEqual(len(self.jobs.sent), 1)

    def test_continue_to_budget(self):
        self.change("create",turns=1,budget=3)
        self.change("approve",revision=1)
        self.jobs.outcome="finished"
        for spent in range(1,4):
            self.leader.reconcile(self.leader.reserve())
            row=self.control.campaigns(self.db)[0]
            self.assertEqual(row["spent"],spent)
            self.assertEqual(row["desired"],"running" if spent<3 else "paused")

    def test_budget_and_pause(self):
        self.enable()
        with self.assertRaises(ValueError):
            self.change("pause", revision=1)
        self.change("pause", revision=2)
        self.change("budget", revision=3, budget=1)
        self.change("resume", revision=4)
        self.jobs.outcome = "finished"
        self.leader.reconcile(self.leader.reserve())
        self.assertIsNone(self.leader.reserve())
        self.assertEqual(self.control.campaigns(self.db)[0]["desired"], "paused")

    def native(self, name="demo"):
        from types import SimpleNamespace
        from unittest.mock import Mock
        if not hasattr(self.jobs, "agent"):
            self.jobs.agent = SimpleNamespace(
                identity={"image": "registry.lab/arc/sandbox@sha256:" + "a"*64,
                          "namespace": "arc-staging-agents"},
                request=Mock(return_value={"metadata": {"uid": "original"}}))
        self.change("create", name, model="native-sandbox")
        self.change("approve", name, revision=1)
        return self.leader.reserve()

    def test_agent_recovery_and_slot(self):
        from unittest.mock import patch
        first, second = self.native(), self.native("other")
        with patch("arc_lab.controller.native.observe", return_value=("submitted", "original", None)):
            self.leader.reconcile(first)
            self.leader.reconcile(second)
        self.assertEqual(self.jobs.agent.request.call_count, 1)
        self.db.close()
        self.db = self.connection()
        self.leader = self.control.Coordinator(self.db, "B", self.jobs)
        def complete(agent, body, uid):
            self.assertEqual(uid, "original")
            role, key = body["spec"]["template"]["spec"]["containers"][0]["args"]
            return "finished", uid, dict(role=role, key=key, value="index" if role=="mastermind" else "set")
        with patch("arc_lab.controller.native.observe", side_effect=complete):
            self.leader.reconcile(first)
            self.leader.reconcile(first)
        self.jobs.outcome = "finished"
        self.leader.reconcile(first)
        self.leader.reconcile(first)
        self.assertEqual(self.jobs.agent.request.call_count, 2)
        receipt = self.db.execute("SELECT receipt FROM arc_usage").fetchone()["receipt"]
        self.assertEqual(set(receipt["turns"]), {"mastermind","worker"})
        self.assertEqual(len(self.jobs.sent), 1)
        self.assertEqual(self.jobs.sent[0]["framework"], "A")

    def test_agent_lost_job_holds_slot(self):
        from unittest.mock import patch
        first, second = self.native(), self.native("other")
        self.jobs.agent.request.side_effect = OSError
        with self.assertRaises(OSError):
            self.leader.reconcile(first)
        with patch("arc_lab.controller.native.observe", return_value=("unknown", None, None)):
            self.leader.reconcile(first)
            self.leader.reconcile(second)
        self.assertEqual(self.jobs.agent.request.call_count, 1)
        self.assertEqual(self.db.execute("SELECT state FROM arc_turn").fetchone()["state"],"unknown")
        self.assertFalse(self.jobs.sent)

    def test_agent_pause_drains_without_new_work(self):
        from unittest.mock import patch
        op = self.native()
        with patch("arc_lab.controller.native.observe", return_value=("submitted","original",None)):
            self.leader.reconcile(op)
        self.change("pause", revision=2)
        with patch("arc_lab.controller.native.observe", return_value=("finished","original",{"value":"index"})):
            self.leader.reconcile(op)
        self.leader.reconcile(op)
        self.assertEqual(self.jobs.agent.request.call_count, 1)
        self.assertFalse(self.jobs.sent)
        self.assertFalse(self.control.active(self.db, "demo"))

    def test_subscription_fail_closed(self):
        from unittest.mock import patch

        with self.assertRaisesRegex(ValueError, "GitHub App access"):
            self.change("create", mode="subscription", package="a" * 40)
        with patch("arc_lab.controller.live.registration",return_value=True):
            self.change("create", mode="subscription", package="a" * 40)
        with self.assertRaises(ValueError):
            self.change("approve", revision=1)
        self.assertIsNone(self.leader.reserve())

    def test_history_scope_and_budget_configuration(self):
        from arc_lab.controller.server import history

        self.change("create")
        self.change("create", "other")
        self.change("configure", revision=1, new_budget=15, objective="Updated")
        row = self.db.execute(
            "SELECT config,budget,desired FROM arc_campaign WHERE name='demo'"
        ).fetchone()
        self.assertEqual(
            (row["budget"], row["config"]["objective"], row["desired"]),
            (15, "Updated", "paused"),
        )
        for campaign in ("demo", "other"):
            self.db.execute(
                "INSERT INTO arc_work(operation,campaign,generation,spec,state) VALUES (%s,%s,1,'{}','finished')",
                (uuid.uuid4(), campaign),
            )
        work, events, _ = history(self.db, "history=demo")
        self.assertEqual([r["campaign"] for r in work], ["demo"])
        self.assertEqual({r["campaign"] for r in events}, {"demo"})
        self.assertEqual(len(history(self.db, "")[0]), 2)

    def test_history_roundtrip(self):
        from arc_lab.controller.legacy import Inventory

        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "fixture.db"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE trial (id INTEGER, payload BLOB)")
            db.execute("INSERT INTO trial VALUES (1,?)", (b"evidence",))
            db.commit()
            db.close()
            inv = Inventory(root)
            inv.database("fixture.db")
            inv.usage.append(("example", "worker", None, {}))

            def save():
                return inv.save(
                    self.db,
                    "demo",
                    "owner/demo",
                    "a" * 40,
                    identity="sample",
                    budget=50,
                    ceiling=20,
                    details={},
                )

            self.assertEqual(save()["action"], "imported")
            self.assertEqual(save()["action"], "verified")
            self.assertEqual(self.control.campaigns(self.db)[0]["unknowns"], 1)
            path.write_bytes(b"different")
            with self.assertRaises(ValueError):
                save()

    def test_pause_before_dispatch(self):
        self.enable()
        op = self.leader.reserve()
        self.change("pause", revision=2)
        self.leader.reconcile(op)
        self.assertEqual(self.jobs.sent, [])
        row = self.control.campaigns(self.db)[0]
        self.assertEqual((row["activity"], row["spent"]), ("paused", 0))

    def test_crash_at_intent_never_resubmits(self):
        self.enable()
        op = self.leader.reserve()
        self.db.execute("UPDATE arc_work SET state='dispatching' WHERE operation=%s", (op,))
        self.jobs.outcome = "unknown"
        self.leader.reconcile(op)
        self.assertEqual(self.jobs.sent, [])
        self.assertEqual(self.control.campaigns(self.db)[0]["activity"], "blocked")


class Subscription(unittest.TestCase):
    def test_rejects_fallback_and_wrong_cli(self):
        from unittest.mock import patch
        from arc_lab.controller import subscription

        with patch.dict(os.environ, {"OPENAI_API_KEY":"dummy"}, clear=True):
            self.assertEqual(subscription.inspect(__file__, "."), "unsupported_provider_environment")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(subscription.inspect(__file__, "."), "unapproved_cli")

    def test_only_chatgpt_session_is_recognized(self):
        from unittest.mock import patch
        import hashlib
        from arc_lab.controller import subscription

        pin = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        with (patch.dict(os.environ, {}, clear=True), patch.object(subscription, "CLI_SHA", pin),
              patch.object(subscription.subprocess, "run") as run):
            run.return_value.returncode = 0
            run.return_value.stdout = b"Logged in with API key"
            self.assertEqual(subscription.inspect(__file__, "."), "unsupported_login")
            run.return_value.stdout = b"Logged in using ChatGPT\n"
            self.assertEqual(subscription.inspect(__file__, "."), "session_detected")
            self.assertEqual(run.call_args.args[0][-2:], ["login","status"])
