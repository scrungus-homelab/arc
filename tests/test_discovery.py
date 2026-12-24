import unittest
from unittest.mock import Mock

from provisioner.discovery import inventory
from provisioner.planner import Binding


class Inventory(unittest.TestCase):
    def setUp(self):
        self.bound = {"one": Binding("one", "stack", "one", 12, True)}
        self.owner = dict(id=12, type="User", login="person")
        self.item = dict(account=self.owner, id=22, app_id=31,
                         suspended_at=None, repository_selection="selected")
        self.repo = dict(id=77, owner=self.owner, archived=False, disabled=False,
                         full_name="person/test")

    def test_id_matching_and_minimal_scope(self):
        other = dict(self.item, account=dict(self.owner, id=42))
        api = Mock(side_effect=[
            [other, self.item],
            dict(permissions={"metadata":"read"}, token="temporary"),
            dict(repositories=[self.repo, dict(self.repo, archived=True)]), None,
        ])
        rows = inventory(self.bound, 31, "jwt", api)
        self.assertEqual(rows, {"one":dict(state="ready", login="person", projects=["person/test"])})
        self.assertEqual(api.call_args_list[1].args,
                         ("POST","/app/installations/22/access_tokens","jwt",{"permissions":{"metadata":"read"}}))
        api.assert_called_with("DELETE","/installation/token","temporary")

    def test_no_tokens_for_unrelated_or_unavailable_installations(self):
        for patch in ({"repository_selection":"all"}, {"app_id":42}, {"suspended_at":"now"},
                      {"account":dict(self.owner, type="Organization")},
                      {"account":dict(self.owner, id=42)}):
            api = Mock(return_value=[dict(self.item, **patch)])
            self.assertEqual(inventory(self.bound,31,"jwt",api)["one"]["projects"], [])
            api.assert_called_once()

    def test_transferred_repo_rejected_and_token_revoked(self):
        api = Mock(side_effect=[
            [self.item],dict(permissions={"metadata":"read"},token="temporary"),
            dict(repositories=[dict(self.repo, owner=dict(self.owner,id=42))]),None,
        ])
        self.assertEqual(inventory(self.bound,31,"jwt",api)["one"]["state"], "unavailable")
        api.assert_called_with("DELETE","/installation/token","temporary")
