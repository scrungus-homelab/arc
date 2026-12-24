from dataclasses import replace
from hashlib import sha256
from unittest import TestCase
from unittest.mock import Mock, patch

from provisioner.github import Repository
from provisioner.planner import Binding
from provisioner.publication import create_personal_ref

class Branch(TestCase):
    def test_create_only(self):
        uid = "70000000-0000-0000-0000-000000000000"
        stack = "u" + sha256(uid.encode()).hexdigest()[:19]
        binding = Binding(uid,stack,uid,123,True)
        source = Repository(1,2,3,"example/project")
        ref = "refs/heads/users/" + stack
        release = "a"*40
        request = Mock(return_value={"ref":ref, "object":{"sha":release}})
        def scoped(*args):
            return args[-1]("token",{"owner":{"type":"Organization"}})
        with patch("provisioner.publication.operate", side_effect=scoped):
            for bad in (replace(binding,stack="owner"),replace(binding,active=False),
                        replace(binding,github=None),replace(binding,subject="other")):
                with self.assertRaises(PermissionError):
                    create_personal_ref(4,"jwt",source,bad,release,lambda:bad,request)
            with self.assertRaises(PermissionError):
                create_personal_ref(4,"jwt",source,binding,release,Mock(side_effect=[binding,None]),request)
            request.assert_not_called()
            self.assertEqual(create_personal_ref(4,"jwt",source,binding,release,lambda:binding,request),ref)
            request.assert_called_once_with("POST","/repos/example/project/git/refs","token",{"ref":ref,"sha":release})

    def test_ready_verified_profiles_only(self):
        import sqlite3
        from provisioner.branches import eligible, reconcile
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE links(uid,github,observed)")
        db.execute("INSERT INTO links VALUES('subject',123,900)")
        route = dict(Subject="subject",ID="test",Ready=True,Source=False)
        doc = dict(Issued=999, Routes=[route])
        load = lambda: eligible(db,doc,1000)
        create = Mock(revision="a"*40)
        reconcile(db,load,create)
        create.assert_not_called()
        route["Source"] = True
        self.assertEqual(eligible(db,doc,1100),{})
        route["Ready"] = False
        self.assertEqual(load(),{})
        route["Ready"] = True
        for _ in range(2):
            reconcile(db,load,create)
        create.assert_called_once()
        self.assertEqual(db.execute("SELECT status FROM source_refs").fetchone()[0],"created")
