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
        tip = {"ref":"refs/heads/main", "object":{"type":"commit","sha":release}}
        request = Mock(side_effect=[tip, {"ref":ref, "object":{"sha":release}}])
        reserve = Mock(return_value=True)
        def scoped(*args):
            return args[-1]("token",{"owner":{"type":"Organization"}})
        with patch("provisioner.publication.operate", side_effect=scoped):
            for bad in (replace(binding,stack="owner"),replace(binding,active=False),
                        replace(binding,github=None),replace(binding,subject="other")):
                with self.assertRaises(PermissionError):
                    create_personal_ref(4,"jwt",source,bad,lambda:bad,reserve,request)
            with self.assertRaises(PermissionError):
                create_personal_ref(4,"jwt",source,binding,Mock(side_effect=[binding,None]),reserve,request)
            request.assert_not_called()
            self.assertEqual(create_personal_ref(4,"jwt",source,binding,lambda:binding,reserve,request),ref)
            reserve.assert_called_once_with(release)
            self.assertEqual(request.call_args_list[0].args,("GET","/repos/example/project/git/ref/heads/main","token"))
            request.assert_called_with("POST","/repos/example/project/git/refs","token",{"ref":ref,"sha":release})

            for bad in (dict(tip,ref="refs/heads/other"),dict(tip,object=dict(type="tag",sha=release)),
                        dict(tip,object=dict(type="commit",sha="bad"))):
                with self.assertRaises(ValueError):
                    create_personal_ref(4,"jwt",source,binding,lambda:binding,reserve,Mock(return_value=bad))
            with self.assertRaises(PermissionError):
                create_personal_ref(4,"jwt",source,binding,Mock(side_effect=[binding,binding,None]),
                                    reserve,Mock(return_value=tip))
            reserve.assert_called_once()
            collision = Mock(return_value=tip)
            with self.assertRaises(PermissionError):
                create_personal_ref(4,"jwt",source,binding,lambda:binding,lambda revision:False,collision)
            collision.assert_called_once_with("GET","/repos/example/project/git/ref/heads/main","token")

    def test_ready_verified_profiles_only(self):
        import sqlite3
        from provisioner.branches import eligible, reconcile
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        route = dict(Subject="subject",ID="test",Ready=True,Source=False)
        doc = dict(Issued=999, Routes=[route])
        load = lambda: eligible(doc,1000)
        tips = iter(("a"*40, "b"*40))
        create = Mock(side_effect=lambda binding,current,reserve: reserve(next(tips)))
        reconcile(db,load,create)
        create.assert_not_called()
        route["Source"] = True
        self.assertEqual(eligible(doc,1100),{})
        self.assertEqual(load(), {})
        route["GitHub"] = 123
        route["Ready"] = False
        self.assertEqual(load(),{})
        route["Ready"] = True
        for _ in range(2):
            reconcile(db,load,create)
        create.assert_called_once()
        self.assertEqual(db.execute("SELECT status FROM source_refs").fetchone()[0],"created")
        other = dict(route,Subject="other",ID="different")
        doc["Routes"]=[route,other]
        with self.assertRaises(ValueError):
            reconcile(db,load,create)
        doc["Routes"]=[other]
        reconcile(db,load,create)
        self.assertEqual(create.call_count,2)
        self.assertEqual(db.execute("SELECT stack FROM source_refs WHERE github=123").fetchone()[0],"different")
        self.assertEqual(db.execute("SELECT COUNT(*) FROM source_refs").fetchone()[0],2)
        self.assertEqual(dict(db.execute("SELECT stack,revision FROM source_refs")),
                         {"test":"a"*40,"different":"b"*40})

    def test_retry_reads_only(self):
        import sqlite3
        from provisioner.branches import reconcile
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        binding = Binding("subject","stack","subject",123,True)
        def create(binding,current,reserve):
            if worker.call_count > 1:
                reserve("a"*40)
            raise OSError()
        worker=Mock(side_effect=create)
        for _ in range(3):
            reconcile(db,lambda:{"subject":binding},worker)
        self.assertEqual(worker.call_count,2)
        self.assertEqual(db.execute("SELECT status,revision FROM source_refs").fetchall(),[("review","a"*40)])
