from dataclasses import replace
import sqlite3
import tempfile
import unittest
from uuid import UUID

from provisioner.planner import Account, Binding, Observed, plan
from provisioner.registry import reconcile

ADMIN = Binding(str(UUID(int=1)), "owner", "owner-sub")
OWNER = Account(ADMIN.uid, True, admin=True, subject=ADMIN.subject)
A = Account(str(UUID(int=2)), True, profile=True, subject="aaa")
B = Account(str(UUID(int=3)), True, profile=True, subject="bbb", github=71)


class Planner(unittest.TestCase):
    def run_plan(self, a=A, saved=(), seen=(), **kwargs):
        return plan(ADMIN, [OWNER, a], saved, seen, complete=True, **kwargs)

    def test_reserve_and_replay(self):
        initial = self.run_plan()
        self.assertEqual([s.action for s in initial.steps], ["prepare"])
        self.assertEqual(initial.blocked[0][1], "await GitHub link")
        retry = self.run_plan(saved=initial.bindings)
        self.assertEqual(initial, retry)
        stack = initial.bindings[0].stack
        ready = Observed(stack, A.uid, True, True)
        release = self.run_plan(saved=initial.bindings, seen=[ready])
        self.assertEqual([s.action for s in release.steps], ["publish"])
        done = self.run_plan(saved=initial.bindings, seen=[replace(ready, routed=True)])
        self.assertFalse(done.steps)

    def test_two_users_and_stable_ids(self):
        result = plan(ADMIN, [OWNER, A, B], [], [], complete=True)
        self.assertEqual(len({b.stack for b in result.bindings}), 2)
        self.assertEqual(result, plan(ADMIN, [B, A, OWNER], result.bindings, [], complete=True))
        self.assertFalse(any(step.stack == "owner" for step in result.steps))
        self.assertFalse(any(step.action in ("branch","grant") for step in result.steps))

    def test_incomplete_then_suspension_and_restore(self):
        row = self.run_plan(B).bindings[0]
        seen = Observed(row.stack, B.uid, True, True, True, True, B.github)
        partial = plan(ADMIN, [], [row], [seen], complete=False)
        self.assertFalse(partial.steps)
        for accounts in ([OWNER], [OWNER, replace(B, suspended=True)]):
            lost = plan(ADMIN, accounts, [row], [seen], complete=True)
            self.assertEqual([s.action for s in lost.steps], ["withdraw","revoke","drain","suspend"])
            withdraw, _, drain, suspend = lost.steps
            self.assertEqual(drain.requires, (withdraw.key,))
            self.assertEqual(suspend.requires, (drain.key,))
            restored = self.run_plan(B, lost.bindings)
            self.assertEqual(restored.bindings[0], replace(row, generation=3))

    def test_grant_sources(self):
        row = self.run_plan(B).bindings[0]
        seen = Observed(row.stack, B.uid, True, True, True, True, B.github)
        explicit = self.run_plan(replace(B, profile=False), [row], [seen])
        self.assertEqual([s.action for s in explicit.steps], ["revoke"])
        for branch, action in [(False,"branch"), (True,"grant")]:
            result = self.run_plan(B, [row], [replace(seen, grant=None, branch=branch)],
                                   source_enabled=True)
            self.assertEqual([s.action for s in result.steps], [action])

    def test_reject_adoption_and_crossed_ids(self):
        row = self.run_plan().bindings[0]
        for saved, uid in [([], A.uid), ([row], B.uid), ([row], None)]:
            result = self.run_plan(saved=saved, seen=[Observed(row.stack, uid)])
            self.assertFalse(result.steps)
            self.assertTrue(result.blocked)
        for account in [replace(A, subject=ADMIN.subject), replace(A, github=True),
                        replace(A, entitled="yes"), replace(A, github=B.github)]:
            with self.assertRaises(ValueError):
                plan(ADMIN, [OWNER, account, B], [], [], complete=True)

    def test_login_gate(self):
        row = self.run_plan().bindings[0]
        state = Observed(row.stack, row.uid, True, True)
        pending = self.run_plan(replace(A, subject=None), [replace(row, subject=None)], [state])
        self.assertFalse(pending.steps)
        mismatch = self.run_plan(replace(A, subject="other"), [row], [replace(state, routed=True)])
        self.assertEqual(mismatch.steps[0].action, "withdraw")
        self.assertEqual(mismatch.bindings[0].subject, A.subject)

    def test_restart_and_stale_snapshot(self):
        with tempfile.TemporaryDirectory() as root:
            for revision in [1, 2]:
                db = sqlite3.connect(root + "/registry.db")
                try:
                    result = reconcile(db, ADMIN, [OWNER, A], [], revision=revision, complete=True)
                    if revision == 1:
                        initial = result
                    self.assertEqual(result, initial)
                    with self.assertRaises(ValueError):
                        reconcile(db, ADMIN, [], [], revision=revision, complete=True)
                    with self.assertRaises(ValueError):
                        reconcile(db, replace(ADMIN,subject="changed"), [], [],
                                  revision=revision+1, complete=True)
                finally:
                    db.close()

class Inventory(unittest.TestCase):
    def test_only_fresh_complete_identity_facts(self):
        from provisioner.observer import decode
        import json
        row = dict(uid=A.uid, entitled=True, profile=True, suspended=False, admin=False)
        row["github"] = None
        doc = dict(version=2, complete=True, issued=100, accounts=[row])
        self.assertEqual(decode(json.dumps(doc), 110), [replace(A, subject=None)])
        for change in (dict(issued=49), dict(issued=111), dict(complete=False),
                       dict(accounts=[dict(row, subject="spoofed")]), dict(version=True), dict(accounts=[dict(row, github=True)])):
            with self.assertRaises(ValueError):
                decode(json.dumps(dict(doc, **change)), 110)

@unittest.skipUnless(__import__("shutil").which("helm"), "requires Helm and PyYAML")
class Stacks(unittest.TestCase):
    def test_render(self):
        import json
        from provisioner.stack import IMAGES, render
        row = plan(ADMIN,[OWNER,A],[],[],complete=True).bindings[0]
        pins = dict(release="b"*40, **{k:"registry.invalid/arc/"+v+"@sha256:"+"a"*64 for k,v in IMAGES.items()})
        opts = dict(git_ca="ZGVtbw==",origin="https://demo.invalid",registry="registry.invalid",
                    management="arc-management",peers=["10.0.0.1/32"])
        stack = render(row,pins,**opts)
        self.assertEqual(stack,render(row,pins,**opts))
        self.assertEqual(len(stack.policies),9)
        self.assertEqual(len(stack.namespaces),3)
        raw = json.dumps(stack.workloads)
        self.assertNotIn(row.uid,raw)
        self.assertIn("ARC_PAIRING_REQUIRED",raw)
        self.assertNotIn("gpu-batch",raw)
        for change in [dict(privateIngress=True),dict(repositories={}),dict(release="main")]:
            with self.assertRaises(ValueError):
                render(row,dict(pins,**change),**opts)
        with self.assertRaises(ValueError):
            render(ADMIN, pins, **opts)

class Certificates(unittest.TestCase):
    def test_isolated_issuers_and_key_ids(self):
        from base64 import b64decode
        try:
            from provisioner.certificates import bundle, x509
        except ModuleNotFoundError as error:
            if error.name == "cryptography":
                self.skipTest("install cryptography for credential checks")
            raise
        authorities = set()
        for name in ("a","b"):
            entries = list(bundle([f"arc-{name}-{role}" for role in
                                   ("controller","inference","evaluation")], pairing=True))
            self.assertEqual(len(entries),4)
            self.assertEqual(len({obj["data"]["ca.crt"] for obj in entries}),1)
            for obj in entries:
                ca, cert = (x509.load_pem_x509_certificate(b64decode(obj["data"][k]))
                            for k in ("ca.crt","tls.crt"))
                cert.verify_directly_issued_by(ca)
                issuer = ca.extensions.get_extension_for_class(x509.SubjectKeyIdentifier)
                kid = cert.extensions.get_extension_for_class(x509.AuthorityKeyIdentifier)
                self.assertEqual(kid.value.key_identifier,issuer.value.digest)
                authorities.add(kid.value.key_identifier)
        self.assertEqual(len(authorities),2)

class WriterTests(unittest.TestCase):
    def test_redelivery_suspension_and_conflict(self):
        import base64
        import json
        try:
            from provisioner.writer import Writer, Fernet
        except ModuleNotFoundError as error:
            if error.name == "cryptography":
                self.skipTest("install requirements-provisioner.txt")
            raise
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        stored = {}
        routes = []
        sources = []
        fail = True

        def api(method, path, data=None):
            nonlocal fail
            if method == "POST":
                if len(stored) == 2 and fail:
                    fail = False
                    raise RuntimeError("interrupted")
                key = path+"/"+data["metadata"]["name"]
                self.assertNotIn(key,stored)
                stored[key] = data
                return data
            if method == "GET":
                if path.endswith("/deployments/arc-controller"):
                    return dict(metadata=dict(generation=1),
                                status=dict(observedGeneration=1,updatedReplicas=1,readyReplicas=1))
                return stored.get(path)
            self.assertEqual(method,"PATCH")
            self.assertEqual(path,"/api/v1/namespaces/arc-router/secrets/arc-personal-routes")
            sources[:] = json.loads(base64.b64decode(data["data"]["source.json"]))["Routes"]
            routes[:] = json.loads(base64.b64decode(data["data"]["routes.json"]))["Routes"]

        key = Fernet.generate_key()
        writer = Writer(Fernet(key),api)
        result = plan(ADMIN,[OWNER,A],[],[],complete=True)
        writer.sync(db,result)
        self.assertEqual(len(stored),2)
        self.assertEqual(routes,[])
        writer = Writer(Fernet(key),api)
        writer.sync(db,result)
        self.assertEqual(len(stored),7)
        keys, = [s for s in stored.values() if s["metadata"]["name"] == "arc-env-v1"]
        self.assertEqual(set(keys["data"]),{"secret","egress"})
        self.assertNotEqual(keys["data"]["secret"],keys["data"]["egress"])
        self.assertEqual(routes[0]["Subject"],A.uid)
        self.assertNotIn(routes[0]["Secret"].encode(),db.execute("SELECT sealed FROM envelopes").fetchone()[0])
        self.assertEqual(sources, [])
        writer.sync(db,result,{A.uid})
        self.assertEqual(sources, [])
        linked = plan(ADMIN,[OWNER,replace(A,github=42)],[],[],complete=True)
        writer.sync(db,linked,{A.uid})
        self.assertRegex(sources[0].pop("GitRead"), r"^[a-f0-9]{64}$")
        self.assertEqual(sources,[dict(Subject=A.uid, ID=routes[0]["ID"], Ready=True, Source=True, GitHub=42)])
        first = routes.copy()
        deactivated = plan(ADMIN,[OWNER],result.bindings,[],complete=True)
        writer.sync(db,deactivated)
        self.assertEqual(routes,[])
        self.assertEqual(writer.parameters()[0]["mode"],"suspended")
        writer.sync(db,result)
        self.assertEqual(first,routes)
        next(iter(stored.values()))["data"]={}
        writer.sync(db,result)
        self.assertEqual(routes,[])
        writer.sync(db,plan(ADMIN,[OWNER],[],[],complete=True))
        self.assertEqual(writer.parameters(),[])

class Renewal(unittest.TestCase):
    def test_renewal_keeps_route_key_and_survives_restart(self):
        import datetime as dt
        import json
        try:
            from provisioner.writer import material, Fernet
        except ModuleNotFoundError as error:
            if error.name == "cryptography":
                self.skipTest("install cryptography")
            raise
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        cipher = Fernet(Fernet.generate_key())
        row, = plan(ADMIN,[OWNER,A],[],[],complete=True).bindings
        old = material(db,cipher,row)
        old["objects"][0]["metadata"]["annotations"]["arc.io/expires"] = dt.datetime.now(dt.timezone.utc).isoformat()
        with db:
            db.execute("UPDATE envelopes SET sealed=?", (cipher.encrypt(json.dumps(old).encode()),))
        new = material(db,cipher,row)
        self.assertEqual(new,material(db,cipher,row))
        self.assertEqual(old["upstream"],new["upstream"])
        self.assertRegex(new["suffix"],"^-[0-9a-f]{16}$")
        for obj in new["objects"]:
            self.assertTrue(obj["immutable"])
            if obj["type"]=="kubernetes.io/tls":
                self.assertTrue(obj["metadata"]["name"].endswith(new["suffix"]))
                self.assertNotEqual(obj["data"]["ca.crt"],old["objects"][0]["data"]["ca.crt"])
