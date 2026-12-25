import subprocess
import unittest
from unittest.mock import Mock, patch
from arc_lab.controller import chat_context as context
from arc_lab.controller.repository import Repository


class Context(unittest.TestCase):
    def test_rank_before_fetching_blobs(self):
        revision = "a" * 40
        big = "b" * 40
        secret = "c" * 40
        match = "d" * 40
        rows = [f"100644 blob {i:040x}\tfile{i}.py" for i in range(10001)]
        rows += [
            f"100644 blob {big}\tbench/lookup.py",
            f"100644 blob {secret}\tprivate/lookup.py",
            f"100644 blob {match}\tlookup.py",
        ]

        def git(cmd, *args, data=None):
            if cmd == "ls-tree":
                self.assertEqual(args, ("-rz", revision))
                return "\0".join(rows).encode()
            if cmd == "fetch":
                self.assertIn("--filter=blob:none", args)
                if data is not None:
                    self.assertIn("--stdin", args)
                    ids = data.decode().splitlines()
                    self.assertIn(match, ids)
                    self.assertNotIn(secret, ids)
                    self.assertEqual(len(ids), 12)
                return b""
            if cmd == "cat-file":
                mode, oid = args
                if mode == "-s":
                    return b"192001" if oid == big else b"10"
                self.assertNotIn(oid, (big, secret))
                return b"lookup" if oid == match else b"password=redacted"
            self.assertEqual(cmd, "remote")

        with patch.object(
            context.repository, "open_repository"
        ) as opened, patch.object(
            context.repository, "app_transport", return_value=True
        ):
            opened.return_value.__enter__.return_value.git = git
            pin, files = context.inspect(
                dict(
                    binding="test", repository="org/test", project={}, revision=revision
                ),
                "lookup",
            )
        self.assertEqual(pin, revision)
        self.assertEqual([row["path"] for row in files], ["lookup.py"])

    def test_denied_read_requires_new_authorization(self):
        denied = subprocess.CalledProcessError(128, "git", stderr=b"HTTP 403")
        with patch.object(
            context, "_inspect", side_effect=[denied, ("a", [])]
        ) as read, patch.object(context.time, "sleep"):
            self.assertEqual(context.inspect({}, ""), ("a", []))
            self.assertEqual(read.call_count, 2)
            self.assertEqual(
                read.call_args_list[0].args[-1], read.call_args_list[1].args[-1]
            )

    def test_error_explanations_are_distinct_and_redacted(self):
        db = Mock()
        db.execute.return_value.fetchall.return_value = []
        t = dict(id="id", repository="example", campaign=None)
        m = dict(ordinal=1, body="hi", guidance=None, parent=None, objective="")
        for failure, expected in [
            (subprocess.TimeoutExpired("private", 10), "timed out"),
            (
                subprocess.CalledProcessError(128, "private", stderr=b"403 private"),
                "verify repository",
            ),
            (
                subprocess.CalledProcessError(128, "private", stderr=b"private"),
                "campaign revision",
            ),
        ]:
            with patch.object(
                context, "inspect", side_effect=failure
            ), self.assertRaisesRegex(context.ContextError, expected) as exc:
                context.build(db, t, m)
            self.assertNotIn("private", str(exc.exception))

    def test_deadline_does_not_start_a_command(self):
        repo = Repository.__new__(Repository)
        repo.deadline = 0
        with self.assertRaises(subprocess.TimeoutExpired):
            repo.git("fetch")
