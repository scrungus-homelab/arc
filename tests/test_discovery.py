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

    def test_expired_projection_cannot_publish_an_empty_inventory(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from provisioner.branches import eligible, fresh_bindings, StaleRoutes
        from provisioner.discovery import refresh

        valid = dict(
            Issued=100,
            Routes=[
                dict(Source=True, Ready=True, Subject="one", ID="stack", GitHub=12)
            ],
        )
        self.assertEqual(eligible(valid, 189), self.bound)
        for now in (99, 190):
            self.assertEqual(eligible(valid, now), {})
            with self.assertRaises(StaleRoutes):
                fresh_bindings(valid, now)
        routes = dict(Issued=100, Routes=[])
        with TemporaryDirectory() as root:
            path = Path(root) / "repositories.json"
            path.write_text("previous")
            with self.assertRaises(StaleRoutes):
                refresh(path.parent, {}, 31, None, lambda: fresh_bindings(routes, 190))
            self.assertEqual(path.read_text(), "previous")
            refresh(path.parent, {}, 31, None, lambda: fresh_bindings(routes, 189))
            self.assertEqual(json.loads(path.read_text())["users"], {})

    def test_id_matching_and_minimal_scope(self):
        other = dict(self.item, account=dict(self.owner, id=42))
        api = Mock(side_effect=[
            [other, self.item],
            dict(permissions={"metadata":"read"}, token="temporary"),
            dict(repositories=[self.repo, dict(self.repo, archived=True)]), None,
        ])
        rows = inventory(self.bound, 31, "jwt", api)
        self.assertEqual(rows, {"one":dict(state="ready", login="person", projects=["person/test"], ids={"person/test":"77"},
            targets={"person/test":dict(owner=12, installation=22, repository=77, full_name="person/test")})})
        self.assertEqual(api.call_args_list[1].args,
                         ("POST","/app/installations/22/access_tokens","jwt",{"permissions":{"metadata":"read"}}))
        api.assert_called_with("DELETE","/installation/token","temporary")

    def test_all_personal_pages(self):
        items = [dict(self.repo, id=100+i,full_name="person/test"+str(i)) for i in range(50)]
        api=Mock(side_effect=[[dict(self.item,repository_selection="all")],
            dict(permissions={"metadata":"read"},token="temporary"),
            dict(repositories=items),dict(repositories=[dict(self.repo,full_name="person/.github")]),None])
        entry=inventory(self.bound,31,"jwt",api)["one"]
        self.assertEqual(len(entry["projects"]),51)
        self.assertEqual(entry["ids"]["person/.github"],"77")

    def test_no_tokens_for_unrelated_or_unavailable_installations(self):
        for patch in ({"repository_selection":"invalid"}, {"app_id":42}, {"suspended_at":"now"},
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

    def test_connect_personal_project(self):
        import time
        from provisioner.checkout import inspect_selection
        request = dict(subject="one", stack="stack", repository="person/test", id="77")
        target = dict(owner=12, installation=22, repository=77, full_name="person/test")
        entry = dict(state="ready", targets={"person/test":target})
        snapshot = dict(issued=time.time()-1, users={"one":entry})
        for branches in ([], [{"name":"main"}]):
            api = Mock(side_effect=[
                self.item,dict(permissions={"contents":"read"},token="temporary"),
                dict(total_count=1,repositories=[dict(self.repo,default_branch="main")]),
                branches,*([dict(commit=dict(sha="f"*40))] if branches else []),None])
            result = inspect_selection(request,snapshot,lambda:self.bound,31,"jwt",api)
            self.assertEqual(result["head"],"f"*40 if branches else "")
            self.assertEqual(api.call_args_list[1].args[-1],
                             dict(repository_ids=[77],permissions={"contents":"read"}))
            api.assert_called_with("DELETE","/installation/token","temporary")
        for overrides in (dict(stack="other"),dict(id="78"),dict(subject="other"),
                          dict(repository="person/other")):
            api = Mock()
            with self.assertRaises((PermissionError,KeyError)):
                inspect_selection(dict(request,**overrides),snapshot,lambda:self.bound,31,"jwt",api)
            api.assert_not_called()
