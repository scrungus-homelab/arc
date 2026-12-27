"""Boundaries for campaign-local claims and one-time imports."""

import json
import os
import unittest
import uuid
from unittest.mock import patch

import test_controller as base
from arc_lab.controller.mcp import registry


class Permissions(unittest.TestCase):
    def test_roles_and_closed_arguments(self):
        for adaptive in (False, True):
            live = dict(knowledge={})
            if adaptive:
                live["evolution"] = {}
            for role, task in [
                ("mastermind", None),
                ("worker", None),
                ("worker", "analist"),
                ("worker", "replication"),
            ]:
                profile = registry.profile(role, dict(live=live, methodology=task))
                names = {t["name"] for t in registry.catalog(profile)}
                self.assertTrue(registry.REPO_READS <= names)
                self.assertIn("knowledge.challenge", names)
                self.assertIn("observations.inspect", names)
                self.assertEqual("knowledge.review" in names, task == "analist")
                self.assertEqual(
                    "methodology.commission" in names,
                    task == "analist" or role == "mastermind",
                )
                self.assertEqual(
                    "evaluators.vote" in names,
                    task == "analist" or role == "mastermind",
                )
                self.assertEqual("goals.review" in names, role == "mastermind")
        for role in registry.RESEARCH:
            self.assertTrue(
                any(t["name"].startswith("knowledge.") for t in registry.catalog(role))
            )
        args = dict(id=5, expected_revision=1, request_id="c", reason="Contradiction")
        for extra in (
            dict(campaign="other"),
            dict(status="validated"),
            dict(id=True),
            dict(author="analist"),
        ):
            with self.assertRaises(ValueError):
                registry.check("worker", "knowledge.challenge", args | extra)


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Claims(unittest.TestCase):
    connection = base.Controller.connection
    change = base.Controller.change

    def setUp(self):
        from arc_lab.controller import graph, knowledge

        base.Controller.setUp(self)
        self.k, self.g = knowledge, graph
        self.change("create")
        self.change("create", name="other")
        package = self.db.execute(
            "SELECT package FROM arc_campaign WHERE name='demo'"
        ).fetchone()["package"]
        self.live = dict(
            transport="mounted-v1",
            turns=3,
            repository="owner/demo",
            base="a" * 40,
            package=package,
            paths=["sort.py"],
            objective="ordering",
            knowledge=dict(methodology_turns=2, sources={"spec": "v2"}),
        )
        self.k.validate(self.live)
        self.db.execute("UPDATE arc_campaign SET mode='subscription'")
        from arc_lab.controller.execution import generate

        self.enterContext(
            patch(
                "arc_lab.controller.execution.generate",
                lambda row: (
                    generate(row)
                    if row.get("github_project")
                    else knowledge.standard(
                        json.loads(os.getenv("TEST_GRANTS", "{}")).get(
                            row["name"], dict(row, turns=0, base="unbound")
                        )
                    )
                ),
            )
        )
        self.enterContext(
            patch.dict(
                os.environ,
                TEST_GRANTS=json.dumps({"demo": self.live, "other": self.live}),
            )
        )
        self.args = dict(
            subject="Ordering",
            claim="Input must be sorted",
            conditions="Contract 2",
            reason="Reviewed input contract",
            type="constraint",
            source="spec",
            evidence_ids=[],
        )

    def command(self, args, tool="knowledge.propose_update", request=None):
        return self.g.command(
            self.db,
            dict(
                campaign="demo",
                action=tool,
                body=args["reason"],
                request=request or str(uuid.uuid4()),
                args=args,
            ),
            "test",
        )["id"]

    def review(self, key, revision, decision="validate"):
        with self.db.transaction():
            return self.k.apply(
                self.db,
                "demo",
                "knowledge.review",
                dict(
                    id=key,
                    expected_revision=revision,
                    decision=decision,
                    reason="Reviewed",
                    evidence_ids=[],
                ),
                self.live,
                self.live["base"],
                "analist",
            )

    def read(self, key, **args):
        return self.k.dashboard(
            self.db, dict(campaign="demo", tool="knowledge.read", id=key, **args)
        )["record"]

    def test_assessments_cover_existing_and_new_evidence_without_spending(self):
        from arc_lab.controller import briefing, storage
        from arc_lab.controller.mcp import operations
        from psycopg.types.json import Jsonb

        db = self.db
        before = db.execute(
            "select desired,revision,spent from arc_campaign where name='demo'"
        ).fetchone()
        spec = dict(live=self.live, revision=1, snapshot=dict(base=self.live["base"]))

        def work(**extra):
            op = uuid.uuid4()
            current = dict(spec, **extra)
            db.execute(
                "INSERT INTO arc_work(operation,campaign,generation,spec,state) VALUES (%s,'demo',1,%s,'finished')",
                (op, Jsonb(current)),
            )
            return dict(campaign="demo", operation=op, spec=current)

        turn = work()
        finding = self.g.node(
            db,
            "demo",
            "finding",
            "Observed improvement",
            "Ordered corpus",
            author="worker",
            operation=turn["operation"],
        )
        self.g.capture(
            db,
            turn,
            "worker",
            dict(state="finished", value=dict(report="Ordered only")),
        )
        self.g.node(db, "demo", "finding", "Unsupported", "", author="worker")
        # Upgrade a pre-existing history twice. No new claim, task or charge.
        db.execute("DROP VIEW arc_awaiting_assessment")
        db.execute("DELETE FROM arc_schema_migration WHERE version>=4")
        storage.migrate(db)
        storage.migrate(db)
        self.assertEqual([r["id"] for r in briefing.pending(db, "demo")], [finding])
        self.assertEqual(briefing.pending(db, "other"), [])
        self.assertEqual(
            self.k.context(db, "demo", spec)["awaiting_assessment"][0]["id"], finding
        )
        args = dict(
            headline="Faster on sorted input",
            assessment="One run",
            next_step="Try shuffling",
            sources=[finding],
        )
        for role in ("worker", "chat_knowledge"):
            with self.assertRaises(ValueError):
                registry.check(
                    role, "campaign.update_briefing", dict(args, request_id="a")
                )
        foreign = self.g.node(db, "other", "finding", "Private", "", author="worker")
        with self.assertRaises(ValueError):
            briefing.validate(db, "demo", "mastermind", dict(args, sources=[foreign]))
        with self.assertRaises(ValueError):
            briefing.validate(db, "demo", "mastermind", dict(args, reviewed=[finding]))

        def deliver(role, values, success=True):
            turn = work(**(dict(methodology="analist") if role == "worker" else {}))
            profile = registry.profile(role, turn["spec"])
            self.assertTrue(
                registry.check(
                    profile, "campaign.update_briefing", dict(values, request_id="a")
                )
            )
            _, entry = operations.mutate(
                db,
                dict(turn, role=role, attempt=uuid.uuid4()),
                "campaign.update_briefing",
                values,
            )
            with patch.object(self.g, "pending", return_value=[entry]):
                self.g.capture(
                    db,
                    turn,
                    role,
                    dict(
                        state="finished" if success else "failed",
                        value=dict(report="Report"),
                    ),
                )

        deliver("mastermind", args)
        review = dict(
            args, headline="Limited scope", concern="One sample", reviewed=[finding]
        )
        deliver("worker", review, False)
        self.assertEqual(len(briefing.pending(db, "demo")), 1)
        deliver("worker", review)
        self.assertFalse(briefing.pending(db, "demo"))
        self.assertFalse(db.execute("SELECT * FROM arc_claim").fetchall())
        self.assertFalse(db.execute("SELECT * FROM arc_method_task").fetchall())
        self.assertEqual(
            db.execute(
                "select desired,revision,spent from arc_campaign where name='demo'"
            ).fetchone(),
            before,
        )
        rows = [dict(name="demo"), dict(name="other")]
        briefing.attach(db, rows)
        view = rows[0]["briefing"]
        self.assertEqual(view["mastermind"]["title"], args["headline"])
        self.assertEqual(view["analist"]["details"]["concern"], review["concern"])
        self.assertEqual([n["id"] for n in rows[1]["briefing"]["recent"]], [foreign])
        self.assertNotIn("analist", rows[1]["briefing"])
        self.assertNotIn(foreign, [r["id"] for r in view["results"]])
        self.assertFalse(self.g.view(db, "demo")["awaiting_assessment"])
        with db.transaction(force_rollback=True):
            for _ in range(30):
                self.g.node(db, "demo", "control", "Pause", "Paused", author="operator")
            context = self.g.context(db, "demo")
            objection = context["last_review_concern"]
            self.assertEqual(objection["id"], view["analist"]["id"])
            self.assertEqual(objection["sources"], review["sources"])
            self.assertEqual(objection["concern"], "One sample")
            self.assertNotIn("last_review_concern", self.g.context(db, "other"))
            deliver("worker", args)
            self.assertNotIn("last_review_concern", self.g.context(db, "demo"))
        self.assertNotIn("latest_decision", view)
        for author, kind in (("mastermind", "decision"), ("analist", "report")):
            for status in ("finished", "failed"):
                self.g.node(db, "demo", kind, "Update", status, author=author, status=status)
        briefing.attach(db, rows)
        view = rows[0]["briefing"]
        self.assertEqual(view["latest_decision"]["body"], "finished")
        self.assertEqual(view["latest_review"]["body"], "finished")
        self.assertEqual(view["mastermind"]["title"], args["headline"])
        self.assertEqual(view["analist"]["details"]["concern"], review["concern"])

    def test_sources_do_not_bury_claims_or_activity(self):
        key = self.command(self.args)
        self.review(key, 1)
        record = self.g.node(
            self.db, "demo", "finding", "Useful finding", "", author="worker"
        )
        for i in range(18):
            self.k.apply(
                self.db,
                "demo",
                "knowledge.propose_update",
                dict(
                    type="assertion",
                    subject="Commit " + str(i),
                    claim="Commit subject",
                    conditions="Unverified",
                    evidence_ids=[],
                    reason="Import",
                ),
                self.live,
                self.live["base"],
                "import",
            )

        def search(origin):
            return self.k.dashboard(
                self.db, dict(campaign="demo", tool="knowledge.search", origin=origin)
            )["items"]

        self.assertEqual([x["id"] for x in search("research")], [key])
        self.assertEqual(len(search("import")), 12)
        self.assertEqual(
            self.g.view(self.db, "demo", limit=5, activity=True)["nodes"][0]["id"],
            record,
        )

    def test_operator_and_dependencies(self):
        req = str(uuid.uuid4())
        key = self.command(self.args, request=req)
        self.assertEqual(key, self.command(self.args, request=req))
        with self.assertRaises(ValueError):
            self.command(self.args | dict(claim="Different"), request=req)
        self.assertEqual(self.read(key)["group"], "leads")
        self.review(key, 1)
        dep = self.command(self.args | dict(subject="Presorted", dependencies=[key]))
        self.review(dep, 1)
        self.assertEqual(self.read(dep)["group"], "current")
        self.assertEqual(
            self.k.dashboard(
                self.db, dict(campaign="demo", tool="knowledge.search", related=key)
            )["items"][0]["id"],
            dep,
        )
        self.command(
            self.args | dict(target_id=key, expected_revision=2, claim="New contract")
        )
        self.assertEqual(self.read(key)["claim"], self.args["claim"])
        self.assertEqual(self.read(key)["pending"]["claim"], "New contract")
        with self.assertRaises(ValueError):
            self.review(key, 2)
        self.review(key, 3)
        self.assertEqual(self.read(key, revision=2)["group"], "history")
        self.assertEqual(self.read(dep)["status"], "stale")
        self.review(key, 4, "withdraw")
        self.assertEqual(self.read(key)["group"], "history")

    def test_scope_and_challenge(self):
        key = self.command(self.args)
        self.review(key, 1)
        self.command(
            dict(id=key, expected_revision=2, reason="Check coverage"),
            "knowledge.challenge",
        )
        item = self.read(key)
        self.assertEqual(item["group"], "current")
        self.assertTrue(item["review"])
        self.review(key, 3, "dispute")
        self.assertEqual(self.read(key)["group"], "warnings")
        with self.assertRaises(ValueError):
            self.k.dashboard(
                self.db, dict(campaign="other", tool="knowledge.read", id=key)
            )
        with self.assertRaises(ValueError):
            self.command(
                self.args
                | dict(
                    dependencies=[
                        self.g.node(
                            self.db, "other", "hypothesis", "test", "", author="worker"
                        )
                    ]
                )
            )
        self.assertEqual(
            self.k.dashboard(self.db, dict(campaign="other", tool="knowledge.search"))[
                "items"
            ],
            [],
        )

    def test_minimums_and_plan(self):
        key = self.command(self.args | dict(type="finding"))
        with self.assertRaises(ValueError):
            self.review(key, 1)
        self.k.apply(
            self.db,
            "demo",
            "knowledge.plan_validation",
            dict(
                id=key,
                expected_revision=1,
                variation="datasets",
                executions=3,
                datasets=2,
                reason="Require diversity",
            ),
            self.live,
            self.live["base"],
            "analist",
        )
        item = self.read(key)
        self.assertIn("datasets 0/2", item["unmet"])
        self.assertIn("executions 0/3", item["unmet"])
        runs = [dict(datasets=x, controls=["ordered"]) for x in (1, 2, 2)]
        self.assertEqual(self.k.requirements({}, item["plan"], runs), [])
        self.assertIn(
            "executions 3/5",
            self.k.requirements(dict(executions=5), item["plan"], runs),
        )
        with self.assertRaises(ValueError):
            self.k.validate(
                self.live
                | dict(
                    knowledge={"methodology_turns": 1, "rules": {"executions": True}}
                )
            )

    def test_precommit_and_counterevidence(self):
        from psycopg.types.json import Jsonb
        from arc_lab.controller.storage import encode, store

        self.live["evaluator"] = "synthetic"
        self.enterContext(
            patch.dict(os.environ, TEST_GRANTS=json.dumps({"demo": self.live}))
        )
        impl = self.g.node(
            self.db, "demo", "implementation", "Candidate", "", author="worker"
        )

        def grade(verdict):
            op = uuid.uuid4()
            spec = dict(live=self.live, snapshot=dict(base=self.live["base"]))
            self.db.execute(
                """INSERT INTO arc_work(operation,campaign,generation,spec,state)
                VALUES (%s,'demo',1,%s,'finished')""",
                (op, Jsonb(spec)),
            )
            result = dict(
                verdict=verdict,
                evidence={"protected": "private marker"},
                operation=str(op),
            )
            self.db.execute(
                """INSERT INTO arc_review(operation,request,job_uid,result)
                VALUES (%s,'{}',%s,%s)""",
                (op, str(uuid.uuid4()), Jsonb(result)),
            )
            key = self.g.node(
                self.db,
                "demo",
                "evaluation",
                "Evaluation",
                "",
                author="evaluator",
                operation=op,
                evidence=store(self.db, encode(result)),
                status=verdict,
            )
            self.g.edge(self.db, "demo", key, impl, "tests")
            self.k.observe(
                self.db,
                dict(spec=spec, campaign="demo", operation=op),
                key,
                [("evaluation", verdict)],
            )
            return key

        first = grade("passed")
        key = self.command(self.args | dict(type="finding", evidence_ids=[first]))
        self.k.apply(
            self.db,
            "demo",
            "knowledge.plan_validation",
            dict(
                id=key,
                expected_revision=1,
                variation="repeatability",
                executions=2,
                reason="Repeat",
            ),
            self.live,
            self.live["base"],
            "analist",
        )
        second = grade("passed")

        def validate(ids):
            return self.k.apply(
                self.db,
                "demo",
                "knowledge.review",
                dict(
                    id=key,
                    expected_revision=2,
                    decision="validate",
                    reason="Repeated",
                    evidence_ids=ids,
                ),
                self.live,
                self.live["base"],
                "analist",
            )

        with self.assertRaises(ValueError):
            validate([first, second, second])
        third = grade("passed")
        validate([second, third])
        self.assertEqual(self.read(key)["group"], "current")
        self.assertFalse(self.read(key)["review"])
        contrary = grade("failed")
        row = self.read(key)
        self.assertEqual(row["challenge"]["evidence_ids"], [contrary])
        self.assertNotIn("private marker", str(row))
        self.assertIn(
            key,
            [
                r["id"]
                for r in self.k.dashboard(
                    self.db,
                    dict(campaign="demo", tool="knowledge.search", queue="review"),
                )["items"]
            ],
        )

    def test_briefing_budget_and_search(self):
        key = self.command(self.args)
        self.review(key, 1)
        self.review(key, 2, "dispute")
        for i in range(18):
            self.command(self.args | dict(subject="Other " + str(i)))
        brief = self.k.context(
            self.db, "demo", dict(live=self.live, snapshot=dict(base=self.live["base"]))
        )
        from arc_lab.controller import scheduling

        campaign = self.db.execute("SELECT * FROM arc_campaign WHERE name='demo'").fetchone()
        plan = scheduling.planning(
            self.db, campaign, dict(live=self.live, operation="absent"), brief
        )
        self.assertFalse(plan["reviews_complete"])
        self.assertFalse(plan["includes_planner"])
        self.assertFalse(plan["assignments_complete"])
        self.assertEqual(brief["knowledge"][0]["id"], key)
        self.assertLessEqual(len(json.dumps(brief["knowledge"]).encode()), 2048)
        page = self.k.dashboard(
            self.db, dict(campaign="demo", tool="knowledge.search", query="Other")
        )
        self.assertEqual(len(page["items"]), 12)
        self.assertEqual(
            len(
                self.k.dashboard(
                    self.db,
                    dict(
                        campaign="demo",
                        tool="knowledge.search",
                        query="Other",
                        before=page["next_before"],
                    ),
                )["items"]
            ),
            6,
        )

    def test_standard(self):
        for n in (0, 3):
            self.assertEqual(
                self.k.standard(dict(turns=n))["knowledge"], dict(methodology_turns=n)
            )
        self.assertEqual(
            self.k.standard(dict(turns=4, evolution=dict(methodology_turns=1)))[
                "knowledge"
            ]["methodology_turns"],
            1,
        )
        with patch.dict(os.environ, TEST_GRANTS="{}"):
            self.command(
                dict(
                    subject="Trial",
                    claim="Try again",
                    type="question",
                    conditions="Here",
                    reason="Review",
                    evidence_ids=[],
                )
            )

    def test_history_import(self):
        from argparse import Namespace
        from arc_lab.controller import knowledge_import, storage
        from psycopg.types.json import Jsonb

        db = self.db
        args = Namespace(
            name="demo", source="history", path=[], commits=None, apply=None
        )
        key = storage.store(db, b"test")
        db.execute("INSERT INTO arc_source VALUES ('demo','history',%s)", (key,))
        payload = dict(
            decision=dict(rationale="Try batching", prediction="Lower overhead"),
            receipt="PRIVATE",
        )
        db.execute(
            "INSERT INTO arc_history VALUES ('demo','history','loop_events',1,'decision',%s)",
            (Jsonb(dict(payload=payload)),),
        )
        self.g.node(db, "other", "finding", "Foreign", "PRIVATE", author="worker")
        before = db.execute("SELECT * FROM arc_campaign WHERE name='demo'").fetchone()
        preview = knowledge_import.run(db, args)
        self.assertNotIn("PRIVATE", str(preview))
        self.assertIn("Try batching", str(preview))
        args.apply = preview["digest"]
        self.g.node(
            db, "demo", "finding", "Local", "Review this result", author="worker"
        )
        with self.assertRaises(ValueError):
            knowledge_import.run(db, args)
        self.assertFalse(db.execute("SELECT * FROM arc_claim").fetchall())
        args.apply = None
        args.apply = knowledge_import.run(db, args)["digest"]
        with db.transaction(force_rollback=True):
            db.execute(
                "UPDATE arc_campaign SET desired='running',approved=revision WHERE name='demo'"
            )
            with self.assertRaisesRegex(ValueError, "pause and drain"):
                knowledge_import.run(db, args)
        with patch.object(
            knowledge_import, "audit", side_effect=ValueError
        ), self.assertRaises(ValueError):
            knowledge_import.run(db, args)
        self.assertFalse(db.execute("SELECT * FROM arc_claim").fetchall())
        receipt = knowledge_import.run(db, args)
        self.assertEqual(receipt, knowledge_import.run(db, args))
        self.assertEqual(
            before,
            db.execute("SELECT * FROM arc_campaign WHERE name='demo'").fetchone(),
        )
        leads = self.k.search(
            db, "demo", dict(queue="review"), self.live, self.live["base"]
        )["items"]
        self.assertEqual(len(leads), 2)
        self.assertTrue(all(d["group"] == "leads" for d in leads))

    def test_repository_import(self):
        import tempfile
        from argparse import Namespace
        from pathlib import Path
        from contextlib import nullcontext
        from arc_lab.controller import knowledge_import as migration, repository

        with tempfile.TemporaryDirectory() as root:
            git = repository.Repository(
                root, Path(root).as_uri(), dict(os.environ, GIT_ALLOW_PROTOCOL="file")
            )
            git.git("init", "-b", "main")
            Path(root, "README.md").write_text("Earlier measurements")
            git.git("add", "README.md")
            git.git(
                "-c",
                "user.name=demo",
                "-c",
                "user.email=demo@example.com",
                "commit",
                "-m",
                "Compare batches",
            )
            args = Namespace(
                name="demo",
                source="repository",
                path=["README.md"],
                commits=1,
                apply=None,
            )
            with patch.object(
                migration.live, "registration", return_value=True
            ), patch.object(
                repository, "open_repository", return_value=nullcontext(git)
            ):
                preview = migration.run(self.db, args)
                self.assertIn("Earlier measurements", str(preview))
                self.assertIn("Compare batches", str(preview))
                args.apply = preview["digest"]
                self.assertEqual(len(migration.run(self.db, args)["claims"]), 2)
                turn = dict(
                    spec=dict(live=self.live, revision=2),
                    campaign="demo",
                    operation=None,
                )
                migration.commission(self.db, turn)
                migration.commission(self.db, turn)
                self.assertEqual(
                    self.db.execute("SELECT purpose FROM arc_method_task").fetchall(),
                    [dict(purpose="analist")],
                )

    def test_create_with_history(self):
        project = dict(
            repository="Owner/new", owner="1", installation="2", id="3", head="a" * 40
        )
        scope = dict(commits=5, paths=["README.md"])
        data = dict(
            action="preview-knowledge",
            name="new",
            repository=project["repository"],
            reason="test",
            objective="test",
            model="subscription-default",
            budget=10,
            request=str(uuid.uuid4()),
            mode="subscription",
            github_id="3",
            discovery=scope,
        )
        from arc_lab.controller import live, repository

        def submit():
            return self.control.change(self.db, data, "test", project=project)

        with self.assertRaises(ValueError):
            self.control.change(self.db, data, "test")
        self.enterContext(patch.object(live, "app_id", return_value="3"))
        access = self.enterContext(patch.object(repository, "open_repository"))
        checkout = access.return_value.__enter__.return_value
        checkout._files.return_value = {"README.md": "Historical work"}
        checkout.git.return_value = b"a" * 40 + b"\tEarlier changes\n"
        preview = submit()
        access.assert_called_with("new", "owner/new", project)
        checkout._files.assert_called_once_with(project["head"], scope["paths"])
        self.assertEqual(len(preview["items"]), 2)
        data.update(action="create-with-knowledge", discovery_digest=preview["digest"])
        with self.assertRaisesRegex(ValueError, "Preview again"):
            self.control.change(
                self.db, data, "test", project=dict(project, head="b" * 40)
            )
        self.assertFalse(
            self.db.execute("SELECT 1 FROM arc_campaign WHERE name='new'").fetchone()
        )
        created = submit()
        self.assertEqual((created["desired"], created["spent"]), ("paused", 0))
        self.assertEqual(submit(), created)
        self.assertEqual(
            len(
                self.db.execute(
                    "SELECT id FROM arc_claim WHERE campaign='new'"
                ).fetchall()
            ),
            2,
        )

    def test_registered_preview(self):
        from arc_lab.controller import knowledge_import, live

        data = dict(
            action="preview-knowledge",
            name="registered",
            repository="owner/registered",
            reason="test",
            objective="test",
            model="subscription-default",
            budget=10,
            request=str(uuid.uuid4()),
            mode="subscription",
            package="a" * 40,
            discovery=dict(commits=5, paths=[]),
        )
        with patch.object(live, "registration", return_value=True), patch.object(
            knowledge_import,
            "git_sources",
            return_value=[("Prior work", "An idea", dict(commit="a" * 40))],
        ):
            preview = self.control.change(self.db, data, "test")
            data.update(
                action="create-with-knowledge", discovery_digest=preview["digest"]
            )
            result = self.control.change(self.db, data, "test")
            self.assertEqual(result["desired"], "paused")
