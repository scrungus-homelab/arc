import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class ProposalAuth(unittest.TestCase):
    def test_installation_token_scope(self):
        from arc_lab.controller import proposals

        installation = dict(
            id=44,
            app_id=12,
            account=dict(login="owner"),
            repository_selection="selected",
        )
        result = dict(
            permissions=dict(pull_requests="write", metadata="read"),
            repositories=[dict(full_name="owner/demo")],
            token="test",
        )
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(proposals.subprocess, "run") as sign,
        ):
            root = Path(d)
            (root / "app-id").write_text("12")
            sign.return_value.stdout = b"test"
            with patch.object(
                proposals, "api", side_effect=[installation, result]
            ) as api:
                self.assertEqual(proposals.app_token(root, "owner/demo"), "test")
                self.assertEqual(
                    api.call_args.args[2],
                    dict(
                        repositories=["demo"], permissions=dict(pull_requests="write")
                    ),
                )
            scoped = dict(installation, permissions={"contents": "read"})
            private = dict(
                result, permissions=dict(result["permissions"], contents="read")
            )
            with patch.object(proposals, "api", side_effect=[scoped, private]) as api:
                self.assertEqual(proposals.app_token(root, "owner/demo"), "test")
                self.assertEqual(
                    api.call_args.args[2],
                    dict(
                        repositories=["demo"],
                        permissions=dict(pull_requests="write", contents="read"),
                    ),
                )
            for unexpected in (
                result,
                dict(
                    private, permissions=dict(private["permissions"], contents="write")
                ),
            ):
                with (
                    patch.object(proposals, "api", side_effect=[scoped, unexpected]),
                    self.assertRaises(ValueError),
                ):
                    proposals.app_token(root, "owner/demo")
            for bad in [
                private,
                dict(result, permissions=dict(pull_requests="write", contents="write")),
                dict(result, repositories=[dict(full_name="owner/other")]),
            ]:
                with (
                    patch.object(proposals, "api", side_effect=[installation, bad]),
                    self.assertRaises(ValueError),
                ):
                    proposals.app_token(root, "owner/demo")
            with patch.object(
                proposals,
                "api",
                return_value=dict(installation, repository_selection="all"),
            ) as api:
                with self.assertRaises(ValueError):
                    proposals.app_token(root, "owner/demo")
                api.assert_called_once()
