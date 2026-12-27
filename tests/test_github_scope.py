import unittest
from dataclasses import replace
from unittest.mock import Mock

from provisioner.github import operate, personal_repository
from provisioner.planner import Binding


class Scope(unittest.TestCase):
    def setUp(self):
        self.binding = Binding("user", "stack", github=2, active=True)
        account = dict(id=2, type="User", login="person")
        self.install = dict(account=account, app_id=3, id=4, suspended_at=None,
                            repository_selection="selected")
        self.repo = dict(owner=account, id=5, full_name="person/test", archived=False, disabled=False)
        self.target = personal_repository(self.binding, self.install, self.repo, 3)

    def test_reject_unlinked_other_owner_and_suspended(self):
        for binding in (replace(self.binding, active=False), replace(self.binding, github=9),
                        replace(self.binding, github=None)):
            with self.assertRaises(PermissionError):
                personal_repository(binding, self.install, self.repo, 3)
        for patch in (dict(suspended_at="today"), dict(repository_selection="unknown"), dict(app_id=7)):
            with self.assertRaises(PermissionError):
                personal_repository(self.binding, self.install | patch, self.repo, 3)

    def test_all_only_for_personal_accounts(self):
        from provisioner.github import check_installation
        broad = self.install | dict(repository_selection="all")
        self.assertEqual(personal_repository(self.binding,broad,self.repo,3), self.target)
        with self.assertRaises(PermissionError):
            check_installation(self.target,broad | dict(account=dict(broad["account"],type="Organization")),3)

    def test_single_repo_and_revocation(self):
        for count, name in [(1, "person/test"), (2, "person/test"), (1, "person/renamed")]:
            api = Mock(side_effect=[self.install, dict(token="temporary", permissions={"contents":"write"}),
                                    dict(total_count=count, repositories=[dict(self.repo,full_name=name)]), None])
            action = Mock()
            args = (api,"jwt",3,self.target,"branch",action)
            if count == 1 and name == "person/test":
                operate(*args)
                action.assert_called_once()
            else:
                with self.assertRaises(PermissionError):
                    operate(*args)
                action.assert_not_called()
            self.assertEqual(api.call_args_list[1].args[-1],
                             {"repository_ids":[5],"permissions":{"contents":"write"}})
            api.assert_called_with("DELETE","/installation/token","temporary")

    def test_prior_success_does_not_authorize_later_operations(self):
        action = Mock()
        grant = dict(token="first", permissions={"contents": "write"})
        api = Mock(side_effect=[
            self.install, grant, dict(total_count=1, repositories=[self.repo]), None,
            self.install, dict(grant, token="second"),
            dict(total_count=1, repositories=[dict(self.repo, id=99)]), None,
            self.install | dict(suspended_at="today"),
        ])
        args = (api, "jwt", 3, self.target, "branch", action)
        operate(*args)
        with self.assertRaisesRegex(PermissionError, "repository changed"):
            operate(*args)
        api.assert_called_with("DELETE", "/installation/token", "second")
        with self.assertRaisesRegex(PermissionError, "installation mismatch"):
            operate(*args)
        api.assert_called_with("GET", "/app/installations/4", "jwt")
        action.assert_called_once_with("first", self.repo)
