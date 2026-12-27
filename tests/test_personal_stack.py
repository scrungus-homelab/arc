import json
import os
import shutil
import subprocess
import unittest
from unittest.mock import MagicMock, patch

STACK = "u" + "1"*19
PIN = "registry.lab/arc/{}@sha256:" + "b"*64


@unittest.skipUnless(shutil.which("helm"),"requires Helm")
class PersonalChart(unittest.TestCase):
    def render(self, **changes):
        values = dict(enabled=True, personalID=STACK, automated=True, routed=True, gitCA="ZGVtbw==",
                      deviceLogin=True, apiPeers=["10.0.0.1/32"],
                      registry="registry.lab", origin="https://"+STACK+".arc.lab",
                      controllerImage=PIN.format("controller"), release="a"*40,
                      subscriptionImage=PIN.format("subscription"),
                      workspaceTransferImage=PIN.format("transfer"))
        values.update(changes)
        namespace = (
            "arc-" + STACK + "-controller" if values["personalID"] else "arc-controller"
        )
        return subprocess.run(
            ["helm", "template", "arc", "deploy/stack", "-n", namespace, "-f", "-"],
            input=json.dumps(values),
            capture_output=True,
            text=True,
        )

    def test_owner_and_personal_render_the_same_runtime_contract(self):
        pins = dict(checksImage=PIN.format("evaluator"))
        owner = dict(
            **pins,
            personalID="",
            automated=False,
            deviceLogin=False,
            repositories={"demo": "example/demo"},
            gitProjects={"demo": {"repository": "example/demo", "id": "77"}}
        )
        main, personal = self.render(**owner), self.render(**pins)
        self.assertNotIn("arc-workspace-ui", main.stdout)
        self.assertIn("configMap: {name: arc-workspace-ui, optional: true}", personal.stdout)
        self.assertIn("mountPath: /var/run/arc-dashboard, readOnly: true", personal.stdout)
        for chart in (main, personal):
            self.assertEqual(chart.returncode, 0, chart.stderr)
            for field in (
                "ARC_MCP_HOST",
                "ARC_CHECKS_IMAGE",
                "ARC_GIT_CA",
                "ARC_GIT_STACK",
                "ARC_GIT_PROJECTS",
                "ARC_SUBSCRIPTION_IMAGE",
                "ARC_TRANSFER_IMAGE",
            ):
                self.assertEqual(chart.stdout.count("name: " + field + ","), 1, field)
            self.assertNotIn("arc-repo-", chart.stdout)
            self.assertNotIn("mountPath: /repos/", chart.stdout)
        self.assertIn('name: ARC_GIT_STACK, value: "owner"', main.stdout)
        self.assertIn("ARC_GIT_PUSH_IDS", main.stdout)
        self.assertNotIn("ARC_GIT_PUSH_IDS", personal.stdout)
        self.assertIn("ARC_PAIRING_REQUIRED", personal.stdout)
        self.assertNotIn("ARC_PAIRING_REQUIRED", main.stdout)
        for key in ("gitCA", "gitProjects", "checksImage", "apiPeers"):
            self.assertNotEqual(self.render(**{**owner, key: ""}).returncode, 0)

        for invalid in (
            dict(repositories={}),
            dict(repositories={"demo": "example/other"}),
            dict(gitProjects={"demo": {"repository": "example/demo", "id": ""}}),
        ):
            failed = self.render(**{**owner, **invalid})
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("must match a registered repository", failed.stderr)

    def test_snapshot_claim_only_mounts_on_controller(self):
        result = self.render(checksImage=PIN.format("evaluator"), snapshotClaim="exports")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("mountPath: /var/run/arc-snapshots, readOnly: true"), 1)
        self.assertIn('persistentVolumeClaim: {claimName: "exports", readOnly: true}', result.stdout)

    def test_runtime_requires_all_dependencies(self):
        for image in ("", "untrusted"):
            self.assertNotEqual(self.render(checksImage=image).returncode, 0)
        for invalid in (dict(gitCA=""), dict(workspaceTransferImage=""), dict(deviceLogin=False),
                        dict(tlsSuffix="-arbitrary"), dict(enrollments={STACK:{"products":{"demo":{}}}}),
                        dict(repositories={"demo":"demo/product"}), dict(gitProjects={"demo":{"id":"77"}})):
            self.assertNotEqual(self.render(checksImage=PIN.format("evaluator"), **invalid).returncode, 0)
        doc = self.render(checksImage=PIN.format("evaluator"),tlsSuffix="-"+"1"*16)
        self.assertEqual(doc.returncode, 0, doc.stderr)
        for required in ("ARC_MCP_HOST","ARC_CHECKS_IMAGE", PIN.format("evaluator"), "port: 9443",
                         "arc-transfer-tls-"+"1"*16,"arc-tools-tls-"+"1"*16,
                         "arc-pairing-tls-"+"1"*16,"arc-scheduler-tls-"+"1"*16):
            self.assertIn(required, doc.stdout)
        for term in ("arc-repo-", "port: 22,", "ARC_CAMPAIGNS", "ARC_PERSONAL_DISPATCH"):
            self.assertNotIn(term, doc.stdout)


class Dispatch(unittest.TestCase):

    def test_publication_uses_only_the_authorized_route(self):
        from arc_lab.controller import live

        controller = live.Live.__new__(live.Live)
        controller.repository = MagicMock()
        repo = controller.repository.return_value.__enter__.return_value
        repo.commit_changes.return_value = "candidate"
        repo.heads.return_value = {"refs/heads/main": "main"}
        campaign = dict(name="demo", repository="example/demo", github_project=None)
        project = dict(id="77", repository="example/demo")
        intent = dict(
            base="base",
            changes={},
            operation="op",
            stamp=10,
            integrate=False,
            commit="candidate",
            main="main",
        )
        env = dict(
            ARC_GIT_STACK="owner",
            ARC_GIT_CA="ca",
            ARC_UPSTREAM="a" * 32,
            ARC_GIT_PROJECTS=json.dumps({"demo": project}),
        )
        with patch.dict(os.environ, env, clear=True), patch.object(
            live, "publish_accepted"
        ) as bridge:
            with self.assertRaisesRegex(ValueError, "permission"):
                controller.send_candidate(campaign, intent)
            os.environ["ARC_GIT_PUSH_IDS"] = '["77"]'
            controller.send_candidate(campaign, intent)
            repo.publish.assert_called_once_with("base", "candidate")
            bridge.assert_not_called()
            os.environ["ARC_GIT_STACK"] = STACK
            with self.assertRaisesRegex(ValueError, "binding"):
                controller.send_candidate(campaign, intent)
            personal = dict(campaign, github_project=project)
            controller.send_candidate(personal, intent)
            bridge.assert_called_once_with(personal, intent)
            controller.repository.assert_called_once_with("demo", "example/demo")

    def test_runtime_dependency_errors(self):
        from arc_lab.controller.server import validate_runtime
        with patch.dict(os.environ, dict(ARC_DEVICE_LOGIN="1", ARC_PAIRING_REQUIRED="1",
                ARC_GIT_CA="ca", ARC_GIT_STACK=STACK, ARC_TRANSFER_IMAGE=PIN.format("transfer"),
                ARC_SUBSCRIPTION_IMAGE=PIN.format("subscription"), ARC_CHECKS_IMAGE=PIN.format("evaluator")), clear=True):
            validate_runtime()
            for key in ("ARC_GIT_CA","ARC_DEVICE_LOGIN","ARC_TRANSFER_IMAGE","ARC_SUBSCRIPTION_IMAGE","ARC_CHECKS_IMAGE"):
                with patch.dict(os.environ,{key:""}), self.assertRaises(ValueError):
                    validate_runtime()

    def test_evaluator_attaches_to_existing_campaign(self):
        from arc_lab.controller import live
        from arc_lab.controller.repository import EMPTY_BASE
        project = dict(repository="demo/product", id="77", head="")
        row = dict(name="demo", mode="subscription", repository=project["repository"], package="",
                   github_project=project, config=dict(model="subscription-default", objective="Test"),
                   budget=200000, spent=0, ceiling=None, unknowns=0, blockers=[])
        grant = dict(evaluator=PIN.format("evaluator"),
                     paths=["**"], repository=project["repository"], id="77")
        with patch.dict(os.environ, dict(ARC_GIT_STACK=STACK, ARC_GIT_CA="ca",
                ARC_UPSTREAM="a"*32, ARC_GIT_PROJECTS=json.dumps({"demo":project}),
                ARC_REPOSITORIES='{"demo":"demo/product"}', ARC_TRANSFER_IMAGE=PIN.format("transfer"),
                ARC_CHECKS_IMAGE=PIN.format("evaluator"),
                ARC_SUBSCRIPTION_IMAGE=PIN.format("subscription")), clear=True):
            self.assertFalse(live.ready(row))
            row["evaluator_grant"] = dict(grant, package=EMPTY_BASE, repository_id="77", resources={})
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
