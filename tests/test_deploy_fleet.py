"""Render the fleet and check the scope of a registered workspace release."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None


def render(chart, namespace, values):
    text = subprocess.check_output(
        ["helm", "template", "arc", "deploy/" + chart, "-n", namespace, "-f", "-"],
        input=json.dumps(values), text=True, stderr=subprocess.PIPE,
    )
    return [doc for doc in yaml.safe_load_all(text) if doc]


@unittest.skipUnless(shutil.which("helm") and yaml, "requires Helm and PyYAML")
class Fleet(unittest.TestCase):
    def setUp(self):
        registry = "registry.example"
        self.values = dict(
            release="b" * 40, host="arc.example", registry=registry,
            repository="https://example.org/arc.git", gitCA="Y2E=",
            accountsNamespace="accounts", apiPeers=["192.0.2.1/32"],
            owner=dict(grmEnabled=True, gitProjects={"demo": dict(id="77", repository="example/demo", draft=True)}),
            router=dict(authHost="login.example", authServiceIP="192.0.2.2",
                        githubGitIP="192.0.2.3", githubApiIP="192.0.2.4",
                        githubApp="example", clusterIssuer="private",
                        sourceRanges=["192.0.2.0/24"]),
        )
        for key, role in dict(controller="controller", subscription="subscription",
                              workspaceTransfer="transfer", checks="evaluator",
                              router="router", publisher="provisioner", provisioner="provisioner").items():
            self.values[key + "Image"] = f"{registry}/arc/{role}@sha256:" + "a"*64

    def test_fleet(self):
        docs = render("fleet", "argocd", self.values)
        self.assertEqual(len(docs), 6)
        children = {}
        for doc in docs:
            kind = doc["kind"]
            if kind not in ("Application", "ApplicationSet"):
                continue
            name = doc["metadata"]["name"]
            spec = doc["spec"] if kind == "Application" else doc["spec"]["template"]["spec"]
            src = spec["source"]
            self.assertEqual(src["targetRevision"], self.values["release"])
            self.assertEqual(src["repoURL"], self.values["repository"])
            params = src["helm"]["valuesObject"]
            ns = spec["destination"]["namespace"]
            if kind == "ApplicationSet":
                uid = "u" + "1"*19
                self.assertIn("{{ .stack }}", params["origin"])
                params.update(personalID=uid, origin="https://" + uid + ".arc.example")
                ns = "arc-" + uid + "-controller"
            rendered = render(src["path"].removeprefix("deploy/"), ns, params)
            if name in ("arc-controller", "arc-personal"):
                self.check_controller_routes(rendered, ns, name == "arc-controller")
            children[name] = json.dumps(rendered)
        self.assertEqual(set(children), {"arc-router", "arc-controller", "arc-management", "arc-personal"})
        for name in ("arc-controller", "arc-personal"):
            self.assertIn(self.values["controllerImage"], children[name])
            self.assertIn(self.values["checksImage"], children[name])
            self.assertNotIn("/proposal-keys/", children[name])
        self.assertIn("ARC_GIT_PUSH_IDS", children["arc-controller"])
        self.assertNotIn("ARC_GIT_PUSH_IDS", children["arc-personal"])
        self.assertNotIn("example/demo", children["arc-personal"])
        self.assertIn(self.values["publisherImage"], children["arc-router"])
        self.assertIn("example/demo", children["arc-router"])
        self.assertIn(self.values["provisionerImage"], children["arc-management"])
        self.assertNotIn(self.values["routerImage"], children["arc-management"])

    def check_controller_routes(self, rendered, namespace, owner):
        # One Egress policy selects the pod into default deny. Check all of its
        # necessary routes in the combined result, including the separate chat policy.
        routes = set()
        for doc in rendered:
            if doc["kind"] != "NetworkPolicy" or doc["metadata"]["namespace"] != namespace:
                continue
            spec = doc["spec"]
            if spec["podSelector"] != {"matchLabels": {"app": "arc-controller"}}:
                continue
            for rule in spec.get("egress", []):
                for peer in rule["to"]:
                    ns = peer.get("namespaceSelector", {}).get("matchLabels", {}).get(
                        "kubernetes.io/metadata.name", namespace)
                    labels = peer.get("podSelector", {}).get("matchLabels", {})
                    if "ipBlock" in peer:
                        ns = peer["ipBlock"]["cidr"]
                    for port in rule["ports"]:
                        routes.add((ns, frozenset(labels.items()), port.get("protocol", "TCP"), port["port"]))

        def route(ns, labels, port, protocol="TCP"):
            return ns, frozenset(labels.items()), protocol, port

        prefix = namespace.removesuffix("-controller")
        expected = {
            route("kube-system", {"k8s-app": "kube-dns"}, 53, protocol) for protocol in ("UDP", "TCP")
        }
        expected.add(route(namespace, {"cnpg.io/cluster": "arc-state"}, 5432))
        expected.add(route("arc-router", {"app": "arc-router"}, 9443))
        for port in (443, 6443):
            expected.add(route(self.values["apiPeers"][0], {}, port))
        for role in ("inference", "evaluation"):
            expected.add(route(prefix + "-" + role, {"app": "arc-transfer"}, 8443))
        for role in (("chat",) if owner else ("chat", "login")):
            expected.add(route(prefix + "-inference", {"app": "arc-subscription", "arc.io/" + role: "v1"}, 8443))
        if owner:
            expected.add(route("gpu-batch", {"app": "arc-transfer", "arc.io/owned": "true"}, 8443))
        self.assertEqual(routes, expected)

    def workspace_pin(self):
        fields = ("controllerImage", "subscriptionImage", "workspaceTransferImage", "checksImage")
        images = {k: self.values[k].replace("a"*64, "d"*64) for k in fields}
        return dict(stack="u"+"1"*19, release="c"*40, **images)

    def test_one_runtime_and_no_other_fleet_changes(self):
        normal = render("fleet", "argocd", self.values)
        pin = self.workspace_pin()
        selected = render("fleet", "argocd", dict(self.values, workspaceRelease=pin))

        def personal(docs):
            app, = [d for d in docs if d["kind"] == "ApplicationSet"]
            return app["spec"]["template"]["spec"]["source"]["helm"].pop("valuesObject")

        base, params = personal(normal), personal(selected)
        self.assertEqual(normal, selected)
        # Evaluate the generated Go conditionals for both generator identities.
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp)
            (chart/"Chart.yaml").write_text("apiVersion: v2\nname: probe\nversion: 0.1.0\n")
            (chart/"templates").mkdir()
            (chart/"templates"/"probe.yaml").write_text(
                'apiVersion: v1\nkind: ConfigMap\nmetadata: {name: probe}\ndata:\n'
                '{{ with .Values }}\n' +
                "".join(f'  {k}: "{v}"\n' for k, v in params.items() if k in pin) + '{{ end }}\n')
            for uid in (pin["stack"], "u"+"2"*19):
                data = yaml.safe_load(subprocess.check_output(
                    ["helm", "template", "probe", chart, "--set-string", "stack="+uid]))["data"]
                expected = dict(base)
                if uid == pin["stack"]:
                    expected.update({k:v for k,v in pin.items() if k != "stack"})
                self.assertEqual(dict(params, **data), expected)
                expected.update(personalID=uid, origin="https://" + uid + ".arc.example")
                manifests = json.dumps(render("stack", "arc-"+uid+"-controller", expected))
                for k in data:
                    self.assertIn(expected[k], manifests)
                    if pin[k] != base[k]:
                        self.assertNotIn(base[k] if uid == pin["stack"] else pin[k], manifests)

    def test_invalid_workspace_release(self):
        pin = self.workspace_pin()
        for bad in (None, {}, dict(pin, stack="owner"), dict(pin, release="main"),
                    dict(pin, origin="https://other"), dict(pin, checksImage="tag"),
                    dict(pin, controllerImage=pin["subscriptionImage"]),
                    dict(pin, stack='u"{{ .stack }}'), dict(pin, checksImage="")):
            with self.subTest(bad=bad), self.assertRaises(subprocess.CalledProcessError):
                render("fleet", "argocd", dict(self.values, workspaceRelease=bad))

    def test_ambiguous_owner_grants_fail_closed(self):
        self.values["owner"]["gitProjects"]["other"] = dict(id="77", repository="other/repo")
        with self.assertRaises(subprocess.CalledProcessError) as failure:
            render("fleet", "argocd", self.values)
        self.assertIn("duplicate owner grant", failure.exception.stderr)
