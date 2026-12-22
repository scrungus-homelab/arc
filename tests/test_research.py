import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from arc_lab.accepted_tip import AcceptedTip
from arc_lab.bounded_loop import run
from arc_lab.research import Research, BRANCH, github_pr


class ResearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "product"
        self.source.mkdir()
        self.git("init", "-qb", "main")
        self.start = self.commit("base")
        self.grade = Mock(return_value=dict(passed=True, benchmark={"checks": 1}))
        self.pr = Mock(return_value="test-url")
        self.open_store()

    def open_store(self):
        self.store = AcceptedTip(self.root / "accepted", self.source, self.start)
        self.addCleanup(self.store.db.close)
        self.project = Research(self.store, str(self.source), "owner/product", self.grade, self.pr, delegate_paths=("src/lib.rs",))

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.source, *args]).decode().strip()

    def commit(self, text, path="src/lib.rs"):
        file = self.source / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text + "\n")
        self.git("add", path)
        self.git("-c", "user.name=test", "-c", "user.email=test@localhost", "commit", "-qm", text)
        return self.git("rev-parse", "HEAD")

    def worker(self, passed=True):
        self.store.admit("job", ["src/lib.rs"], "a"*64)
        return self.store.finish("job", {"src/lib.rs": b"worker\n"}, lambda *_: (passed, "b"*64))

    def test_poll_resume_and_failed_grade(self):
        self.project.poll()
        upstream = self.commit("fix")
        view = self.project.offer()
        self.assertIn("+fix", view["diff"])
        self.project.act(view, "upstream:defer", "finish benchmark")
        self.open_store()
        view = self.project.poll()
        self.assertEqual(view["reviewed"], upstream)
        self.assertEqual(view["integrated"], self.start)
        self.grade.return_value = {"passed": False}
        self.project.act(view, "upstream:merge", "check now")
        self.assertEqual(self.git("rev-parse", BRANCH), self.start)
        self.grade.return_value = {"passed": True}
        result = self.project.act(view, "upstream:merge", "retry")
        self.assertEqual(self.git("rev-parse", BRANCH), result["candidate"])
        self.assertEqual(self.project.poll()["integrated"], upstream)
        self.assertEqual(self.git("rev-parse", "main"), upstream)
        self.assertEqual(self.project.choices(self.project.poll()), {})

    def test_stale_decision_and_diverged_remote(self):
        self.commit("one")
        view = self.project.offer()
        head = self.commit("two")
        result = self.project.act(view, "upstream:merge", "try")
        self.assertIn("stale", result["outcome"])
        self.grade.assert_not_called()
        self.git("update-ref", BRANCH, head)
        with self.assertRaisesRegex(ValueError, "independently"):
            self.project.poll()

    def test_conflict_and_delegated_resolution(self):
        self.worker()
        self.commit("upstream")
        view = self.project.offer(True)
        self.assertEqual(view["conflicts"], ["src/lib.rs"])
        self.assertNotIn("upstream:merge", view["actions"])
        self.assertIn("upstream:delegate", view["actions"])
        self.project.act(view, "upstream:adapt", "combine", '{"src/lib.rs":"research"}',
                         ("src/lib.rs", b"resolved\n"))
        self.assertEqual(self.git("show", BRANCH + ":src/lib.rs"), "resolved")
        self.assertEqual(self.git("show", "main:src/lib.rs"), "upstream")
        self.assertEqual(self.project.poll()["history"][0]["action"], "upstream:delegate")

    def test_delegation_cannot_restore_deleted_file(self):
        self.worker()
        self.git("rm", "-q", "src/lib.rs")
        self.git("-c", "user.name=test", "-c", "user.email=test@localhost",
                 "commit", "-qm", "remove file")
        view = self.project.offer(True)
        self.assertEqual(view["conflicts"], ["src/lib.rs"])
        self.assertNotIn("upstream:delegate", view["actions"])
        with self.assertRaisesRegex(ValueError, "outside conflict scope"):
            self.project.act(view, "upstream:adapt", "restore",
                             replacement={"src/lib.rs": b"restored"})
        self.grade.assert_not_called()

    def test_delegate_only_complete_approved_conflict_set(self):
        paths = ("src/lib.rs", "src/helper.rs")
        self.commit("base helper", paths[1])
        self.project.act(self.project.offer(), "upstream:merge", "include helper")
        self.store.admit("pair", list(paths), "a"*64)
        self.store.finish("pair", dict.fromkeys(paths, b"research\n"),
                          lambda *_: (True, "b"*64))
        for path in paths:
            self.commit("upstream", path)
        view = self.project.offer(True)
        self.assertCountEqual(view["conflicts"], paths)
        self.assertNotIn("upstream:delegate", view["actions"])
        tip = self.git("rev-parse", BRANCH)
        self.grade.reset_mock()

        def submit(files):
            return self.project.act(view, "upstream:adapt", "combine", replacement=files)

        pair = dict(zip(paths, (b"combined\n", b"helper\n")))
        with self.assertRaises(ValueError):
            submit(pair)
        self.project.delegate_paths = frozenset(paths)
        view = self.project.offer(True)
        self.assertIn("upstream:delegate", view["actions"])
        for invalid in ({}, {paths[0]: b"partial"}, {**pair, ".arc/config": b"x"},
                        dict.fromkeys(paths, b"x"*131073),
                        {**pair, paths[1]: b"bad\0"}, {**pair, paths[1]: b"<<<<<<< HEAD"}):
            with self.assertRaises(ValueError):
                submit(invalid)
        self.grade.assert_not_called()
        self.grade.return_value = {"passed": False}
        self.assertEqual(submit(pair)["outcome"], "failed")
        self.assertEqual(self.git("rev-parse", BRANCH), tip)
        self.assertEqual(self.project.poll()["history"][0]["outcome"], "failed")
        self.grade.return_value = {"passed": True}
        self.assertEqual(submit(pair)["outcome"], "accepted")
        for path, content in pair.items():
            self.assertEqual(self.git("show", BRANCH + ":" + path), content.decode().strip())
            self.assertEqual(self.git("show", "main:" + path), "upstream")

    def test_worker_publication_and_proposal_retry(self):
        candidate = self.worker()["candidate"]
        self.open_store()
        view = self.project.poll()
        self.assertEqual(self.git("rev-parse", BRANCH), candidate)
        self.assertEqual(self.store.admit("next", ["src/lib.rs"], "b"*64)["base"], candidate)
        self.grade.return_value = {"passed": True}
        self.project.act(view, "research:propose", "missing benchmark")
        self.pr.assert_not_called()
        self.grade.return_value = {"passed": True, "benchmark": {"elapsed": 5}}
        for _ in range(2):
            self.assertEqual(self.project.act(view, "research:propose", "ready")["url"], "test-url")
        self.pr.assert_called_once()
        self.assertEqual(self.git("rev-parse", self.pr.call_args.args[1]), candidate)
        self.assertEqual(self.git("rev-parse", "main"), self.start)

    def test_draft_retry_only_observes_original_snapshot(self):
        candidate = self.worker()["candidate"]
        view = self.project.poll()
        calls=[]
        def draft(*args,lookup_only=False):
            calls.append((args,lookup_only))
            if not lookup_only:
                raise TimeoutError("lost response")
            return "test-url"
        self.project.propose=draft
        with self.assertRaises(TimeoutError):
            self.project.act(view,"research:propose","original")
        self.open_store()
        self.project.propose=draft
        result=self.project.act(view,"research:propose","changed")
        self.assertEqual(result["url"],"test-url")
        self.assertEqual(calls,[(calls[0][0],False),(calls[0][0],True)])
        self.grade.assert_called_once()
        self.assertEqual(self.git("rev-parse","arc/proposal-"+candidate),candidate)

    @patch("arc_lab.research.subprocess.run")
    def test_unconfirmed_delivery_never_reposts(self, run):
        run.return_value.stdout = "[]"
        with self.assertRaisesRegex(ValueError, "reconcile"):
            github_pr("owner/product", "arc/proposal-"+"a"*40, "test", "result", lookup_only=True)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][:3], ["gh", "pr", "list"])

    def test_existing_snapshot_is_never_fast_forwarded(self):
        candidate = self.worker()["candidate"]
        view = self.project.poll()
        branch="arc/proposal-"+candidate
        self.git("branch",branch,self.start)
        with self.assertRaisesRegex(ValueError,"changed independently"):
            self.project.act(view,"research:propose","review")
        self.assertEqual(self.git("rev-parse",branch),self.start)
        self.pr.assert_not_called()

    def test_changed_research_during_benchmark(self):
        self.worker()
        view = self.project.poll()
        def race(*args):
            self.git("update-ref",BRANCH,self.start)
            return {"passed":True,"benchmark":{"elapsed":5}}
        self.grade.side_effect=race
        with self.assertRaisesRegex(ValueError,"stale proposal"):
            self.project.act(view,"research:propose","review")
        self.pr.assert_not_called()

    def test_rejection_never_published(self):
        self.worker(False)
        self.project.poll()
        self.assertEqual(self.git("rev-parse", BRANCH), self.start)

    def test_planner_polls_each_turn_and_resume(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        packets = []
        def plan(packet):
            packets.append(packet)
            if len(packets) == 1:
                self.commit("during planning")
                choice = "trial"
            else:
                self.assertNotIn("trial2", packet["available"])
                choice = "upstream:merge"
            return dict(choice=choice, rationale="ready", prediction="ok", alternatives="none"), dict(thread=str(len(packets)), usage=dict(input_tokens=1,output_tokens=2))
        def invoke():
            return run(db, {}, {"trial": "one", "trial2": "two"}, plan, lambda key: ({}, {}),
                       research=self.project)
        invoke()
        self.assertEqual(len(packets), 2)
        self.assertIn("+during planning", packets[1]["research"]["diff"])
        self.assertEqual(self.project.state()["integrated"], self.git("rev-parse", "main"))
        with unittest.mock.patch.object(self.project, "poll", wraps=self.project.poll) as poll:
            invoke()
            poll.assert_called_once()



    def test_scoped_adaptation_and_unrelated_edit_refused(self):
        self.commit("upstream text")
        view = self.project.offer()
        result = self.project.act(view, "upstream:adapt", "scope check",
                                  json.dumps({"other": {"old": "x", "new": "y"}}))
        self.assertEqual(result["outcome"], "path outside upstream change")
        self.grade.assert_not_called()
        self.project.act(view, "upstream:adapt", "retain compatibility",
                         json.dumps({"src/lib.rs": {"old": "text", "new": "adapted"}}))
        self.assertEqual(self.git("show", BRANCH+":src/lib.rs"), "upstream adapted")

    def test_interrupted_publication_recovers(self):
        from unittest.mock import patch
        self.project.poll()
        self.commit("fix")
        view = self.project.offer()
        real = self.project.git
        def interrupt(*args, **kwargs):
            if args[0] == "push":
                raise TimeoutError("network")
            return real(*args, **kwargs)
        with patch.object(self.project, "git", side_effect=interrupt), self.assertRaises(TimeoutError):
            self.project.act(view, "upstream:merge", "merge")
        self.open_store()
        self.assertEqual(self.project.poll()["tip"], self.git("rev-parse", BRANCH))
        self.grade.assert_called_once()
