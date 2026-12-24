import sqlite3
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from provisioner import link


class Linking(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        link.setup(self.db)
        self.cfg = dict(id=7, client_id="client", client_secret="secret")
        self.owner = dict(type="User", id=9, login="user")
        self.install = dict(id=3, app_id=7, account=self.owner,
                            suspended_at=None, repository_selection="selected")
        self.repo = dict(owner=self.owner, id=100, full_name="user/test",
                         archived=False, disabled=False)

    def begin(self, uid="abc"):
        url = link.begin(self.db, self.cfg, uid, "session")
        params = parse_qs(urlsplit(url).query)
        self.assertEqual(params["code_challenge_method"], ["S256"])
        return "code=once&state=" + params["state"][0]

    def request(self, path, token=None, data=None, host=None):
        if path == "/login/oauth/access_token":
            self.assertTrue(data["code_verifier"])
            self.assertEqual(host, "github.com")
            return {"access_token": "sensitive"}
        self.assertEqual(token, "sensitive")
        if path == "/user":
            return self.owner
        if path == "/user/installations?per_page=100":
            return dict(total_count=1, installations=[self.install])
        self.assertTrue(path.startswith("/user/installations/3/repositories?"))
        return dict(total_count=1, repositories=[self.repo])

    @patch.object(link,"revoke")
    def test_session(self, revoke):
        query = self.begin()
        for uid, key, q in [("abc","other",query), ("def","session",query),
                            ("abc","session",query+"&code=twice")]:
            with self.assertRaises(ValueError):
                link.finish(self.db,self.cfg,uid,key,q,self.request)
        revoke.assert_not_called()
        link.finish(self.db,self.cfg,"abc","session",query,self.request)
        revoke.assert_called_once()
        self.assertEqual(link.status(self.db,"abc")["projects"], ["user/test"])
        self.assertEqual(link.status(self.db,"def")["projects"], [])
        with self.assertRaises(ValueError):
            link.finish(self.db,self.cfg,"abc","session",query,self.request)
        with self.assertRaises(sqlite3.IntegrityError):
            link.finish(self.db,self.cfg,"def","session",self.begin("def"),self.request)
        self.install["suspended_at"]="now"
        link.finish(self.db,self.cfg,"abc","session",self.begin(),self.request)
        self.assertEqual(link.status(self.db,"abc")["projects"], [])
        self.assertNotIn("sensitive", "".join(self.db.iterdump()))

    @patch.object(link,"revoke")
    def test_fail_closed(self, revoke):
        self.repo["owner"] = dict(self.owner, id=8)
        with self.assertRaises(PermissionError):
            link.finish(self.db,self.cfg,"abc","session",self.begin(),self.request)
        revoke.assert_called_once()
        self.assertIsNone(link.status(self.db,"abc")["login"])
