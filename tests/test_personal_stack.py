import hashlib
import json
import os
import shutil
import subprocess
import unittest
from unittest.mock import patch

STACK = "u" + "1"*19
PIN = "registry.lab/arc/{}@sha256:" + "b"*64


@unittest.skipUnless(shutil.which("helm"),"requires Helm")
class PersonalChart(unittest.TestCase):
    def render(self, **changes):
        values = dict(enabled=True, personalID=STACK, automated=True, routed=True, gitCA="ZGVtbw==",
                      subscriptionDispatch=True, deviceLogin=True, apiPeers=["10.0.0.1/32"],
                      registry="registry.lab", origin="https://"+STACK+".arc.lab",
                      controllerImage=PIN.format("controller"), release="a"*40,
                      subscriptionImage=PIN.format("subscription"),
                      workspaceTransferImage=PIN.format("transfer"))
        values.update(changes)
        return subprocess.run(["helm","template","arc","deploy/stack","-n","arc-"+STACK+"-controller",
                               "-f","-"],input=json.dumps(values),capture_output=True,text=True)

    def test_portable(self):
        doc = self.render(checksImage=PIN.format("evaluator"))
        self.assertEqual(doc.returncode,0,doc.stderr)
        for required in ("ARC_MCP_HOST","ARC_CHECKS_IMAGE", "ARC_PERSONAL_DISPATCH",PIN.format("evaluator")):
            self.assertIn(required,doc.stdout)
        self.assertNotEqual(self.render(checksImage="untrusted").returncode,0)

    def test_bind_only_the_selected_stack(self):
        grant=dict(policy="c"*64,products={"demo":dict(
            full_name="Demo/Product",repository="1234567890",evaluator=PIN.format("evaluator"))})
        other="u"+"2"*19
        own=self.render(enrollments={STACK:grant})
        self.assertEqual(own.returncode,0,own.stderr)
        self.assertIn("ARC_PERSONAL_DISPATCH",own.stdout)
        self.assertIn("demo/product",own.stdout)
        self.assertNotIn("demo/product",self.render(enrollments={other:grant}).stdout)
        self.assertNotEqual(self.render(enrollments={STACK:grant,other:grant}).returncode,0)
        self.assertNotEqual(self.render(enrollments={STACK:grant},
                                       reservedRepositories=["demo/product"]).returncode,0)

    def test_generated_binding_without_policy_secret(self):
        product = dict(full_name="demo/product", repository="77", evaluator=PIN.format("evaluator"), paths=["**"])
        binding = dict(automatic=True, transport="mounted-v1", repository="demo/product", id="77",
                       evaluator=product["evaluator"], paths=["**"])
        raw = json.dumps({"demo": binding}, sort_keys=True, separators=(",", ":"))
        grant = dict(automatic=True, policy=hashlib.sha256(raw.encode()).hexdigest(), products={"demo": product})
        result = self.render(enrollments={STACK:grant})
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn(json.dumps(raw),result.stdout)
        self.assertNotIn("arc-policies-",result.stdout)
        product["paths"] = ["src/"]
        self.assertNotEqual(self.render(enrollments={STACK:grant}).returncode,0)

    def test_dispatch_and_rotation(self):
        base = self.render()
        self.assertEqual(base.returncode,0,base.stderr)
        self.assertNotIn("ARC_PERSONAL_DISPATCH",base.stdout)
        self.assertNotIn("enforce: privileged",base.stdout)
        self.assertNotEqual(self.render(personalDispatch=True).returncode,0)
        self.assertNotEqual(self.render(tlsSuffix="-arbitrary").returncode,0)
        binding = dict(repositories={"demo":"demo/product"}, privatePolicyDigest="c"*64,
                       gitProjects={"demo":dict(id="77",repository="demo/product")}, campaigns={"demo":dict(transport="mounted-v1",
                                                                        evaluator=PIN.format("evaluator"))})
        self.assertNotEqual(self.render(**binding).returncode,0)
        approved = self.render(**binding,personalDispatch=True,tlsSuffix="-"+"1"*16)
        self.assertEqual(approved.returncode,0,approved.stderr)
        self.assertNotIn("arc-repo-",approved.stdout)
        self.assertNotIn("port: 22,",approved.stdout)
        self.assertIn("port: 9443",approved.stdout)
        for expected in ("ARC_PERSONAL_DISPATCH","ARC_GIT_PROJECTS","arc-policies-"+"c"*64,
                         "arc-transfer-tls-"+"1"*16,"arc-tools-tls-"+"1"*16,
                         "arc-pairing-tls-"+"1"*16,"arc-scheduler-tls-"+"1"*16):
            self.assertIn(expected,approved.stdout)
        binding["campaigns"]["demo"]["transport"]="inline"
        self.assertNotEqual(self.render(**binding,personalDispatch=True).returncode,0)


class Dispatch(unittest.TestCase):
    def test_digest_and_enrollment(self):
        from arc_lab.controller.server import personal_dispatch
        raw = json.dumps({"demo":{"transport":"mounted-v1"}})
        with patch.dict(os.environ,dict(ARC_DEVICE_LOGIN="1",ARC_WORKSPACE_TRANSPORT="mounted-v1",
                                       ARC_REPOSITORIES='{"demo":"demo/product"}',ARC_CAMPAIGNS=raw,
                                       ARC_POLICY_SHA=hashlib.sha256(raw.encode()).hexdigest()),clear=True):
            self.assertFalse(personal_dispatch())
            os.environ["ARC_PERSONAL_DISPATCH"]="1"
            with self.assertRaises(ValueError):
                personal_dispatch()
            with patch("arc_lab.controller.live.registration",return_value=True):
                self.assertTrue(personal_dispatch())
                os.environ["ARC_CAMPAIGNS"]=raw+" "
                with self.assertRaises(ValueError):
                    personal_dispatch()

    def test_evaluator_attaches_to_existing_campaign(self):
        from arc_lab.controller import live
        from arc_lab.controller.repository import EMPTY_BASE
        project = dict(repository="demo/product", id="77", head="")
        row = dict(name="demo", mode="subscription", repository=project["repository"], package="",
                   github_project=project, config=dict(model="subscription-default", objective="Test"),
                   budget=200000, spent=0, ceiling=None, unknowns=0, blockers=[])
        grant = dict(automatic=True, transport="mounted-v1", evaluator=PIN.format("evaluator"),
                     paths=["**"], repository=project["repository"], id="77")
        with patch.dict(os.environ, dict(ARC_PERSONAL_DISPATCH="1", ARC_GIT_STACK=STACK, ARC_GIT_CA="ca",
                ARC_UPSTREAM="a"*32, ARC_GIT_PROJECTS=json.dumps({"demo":project}),
                ARC_REPOSITORIES='{"demo":"demo/product"}', ARC_WORKSPACE_TRANSPORT="mounted-v1",
                ARC_SUBSCRIPTION_IMAGE=PIN.format("subscription"), ARC_CAMPAIGNS="{}"), clear=True):
            self.assertFalse(live.ready(row))
            os.environ["ARC_CAMPAIGNS"] = json.dumps({"demo":grant})
            policy, admission = live.admission(row)
            self.assertTrue(admission["eligible"], admission)
            self.assertEqual(policy["base"], EMPTY_BASE)
            self.assertEqual(policy["resources"]["gpu_count"],0)
            self.assertEqual(policy["evaluator"],grant["evaluator"])
            row["config"]["objective"] = "Changed"
            self.assertNotEqual(policy,live.policy(row))
            row["budget"] = 1
            self.assertTrue(live.ready(row))
            row["budget"] = 0
            self.assertFalse(live.ready(row))
            row["budget"] = 200000
            project["id"] = "88"
            self.assertFalse(live.ready(row))


class Portable(unittest.TestCase):
    def test_checks(self):
        from arc_lab.controller.checks import grade
        rule=dict(path="result.json",test="json-equals",value='{"a":1}')
        req=dict(operation="test",role="grade",criteria=dict(checks=[rule]),files={},
            paths=["**"],changes={"result.json":'{ "a": 1 }'})
        self.assertEqual(grade(req)["verdict"],"passed")
        req["changes"]["result.json"]="broken"
        self.assertEqual(grade(req)["verdict"],"failed")
        rule["path"]=".arc/private"
        with self.assertRaises(ValueError):
            grade(req)
