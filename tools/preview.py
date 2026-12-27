"""Create an isolated ARC stack on the current operator cluster. See docs/previews.md."""

import argparse
import json
import re
import secrets
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import yaml
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from provisioner.writer import material

IMAGES = {
    "controllerImage": "controller",
    "subscriptionImage": "subscription",
    "workspaceTransferImage": "transfer",
    "checksImage": "evaluator",
}
DEPLOYS = {
    "arc-controller": "arc-preview-controller",
    "arc-provider": "arc-preview-provider",
}
LABEL = "arc.io/preview"
POLICIES = ("claims", "subscription-jobs", "subscription-pods")
ROLES = ("controller", "inference", "evaluation")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def output(*cmd, data=None):
    return subprocess.check_output(cmd, input=data, text=True).strip()


def values(source, directory, base, stack):
    spec = source["helm"]["valuesObject"]
    require(source["targetRevision"] == spec["release"] == base, "fleet base changed")
    require(re.fullmatch("[a-f0-9]{40}", base), "invalid base")
    require(re.fullmatch("u[a-f0-9]{19}", stack), "invalid preview")
    v = {
        k: spec[k]
        for k in (
            "enabled",
            "routed",
            "agentSecrets",
            "apiPeers",
            "automated",
            "deviceLogin",
            "gitCA",
            "registry",
        )
    }
    require(all(v.values()), "incomplete personal stack")
    require(
        re.fullmatch(r"[a-z0-9][a-z0-9.-]*(:[0-9]+)?", v["registry"]),
        "invalid registry",
    )
    v.update(
        personalID=stack,
        origin="https://preview.invalid",
        release=(directory / "revision").read_text().strip(),
    )
    require(re.fullmatch("[a-f0-9]{40}", v["release"]), "invalid revision")
    for key, role in IMAGES.items():
        pin = (directory / ("pin-" + role)).read_text().strip()
        require(re.fullmatch("sha256:[a-f0-9]{64}", pin), "invalid image digest")
        v[key] = f"{v['registry']}/arc/{role}@{pin}"
    return v


def scope(docs, stack):
    require(re.fullmatch("u[a-f0-9]{19}", stack), "invalid preview")
    prefix = "arc-" + stack + "-"
    spaces = {prefix + r for r in ROLES}
    seen = set()
    for obj in docs:
        if not obj:
            continue
        kind, meta = obj["kind"], obj["metadata"]
        name, ns = meta["name"], meta.get("namespace")
        if kind == "Namespace":
            require(not ns and name in spaces, "unexpected namespace")
        elif kind in ("ValidatingAdmissionPolicy", "ValidatingAdmissionPolicyBinding"):
            require(
                not ns and name in {prefix + p for p in POLICIES}, "unexpected policy"
            )
            if kind.endswith("Binding"):
                spec = obj["spec"]
                require(
                    spec["policyName"] == name
                    and spec["matchResources"]["namespaceSelector"]
                    == {
                        "matchExpressions": [
                            {
                                "key": "kubernetes.io/metadata.name",
                                "operator": "In",
                                "values": [prefix + "inference", prefix + "evaluation"],
                            }
                        ]
                    },
                    "policy reaches outside preview",
                )
        else:
            require(ns in spaces, "resource outside preview")
            if name == "arc-bootstrap" and kind in ("Role", "RoleBinding"):
                continue  # One-time bootstrap below. No ongoing management access.
            if kind == "Deployment":
                meta["name"] = DEPLOYS[name]
        meta.setdefault("labels", {})[LABEL] = stack
        seen.add((kind, name))
        yield obj
    for kind, names in (
        ("Namespace", spaces),
        ("Deployment", DEPLOYS),
        ("ValidatingAdmissionPolicy", [prefix + p for p in POLICIES]),
        ("ValidatingAdmissionPolicyBinding", [prefix + p for p in POLICIES]),
    ):
        require(all((kind, name) in seen for name in names), "incomplete stack")


def create(objects, dry=False, sensitive=False):
    cmd = ["kubectl", "create", "-f", "-"]
    if dry:
        cmd.append("--dry-run=server")
    result = subprocess.run(
        cmd,
        check=False,
        input=json.dumps({"apiVersion": "v1", "kind": "List", "items": objects}),
        text=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    if result.returncode:
        raise RuntimeError(
            "preview credential creation failed" if sensitive else result.stderr
        )


def check(directory):
    p = json.loads((directory / "preview.json").read_text())
    stack = p["stack"]
    require(re.fullmatch("u[a-f0-9]{19}", stack), "invalid preview")
    for role in ROLES:
        ns = f"arc-{stack}-{role}"
        labels = json.loads(output("kubectl", "get", "ns", ns, "-o", "json"))[
            "metadata"
        ]["labels"]
        require(labels.get(LABEL) == stack, "namespace ownership mismatch")
    ns = f"arc-{stack}-controller"
    pods = json.loads(output("kubectl", "-n", ns, "get", "pods", "-o", "json"))["items"]
    for app in DEPLOYS:
        matches = [o for o in pods if o["metadata"]["labels"].get("app") == app]
        require(len(matches) == 1, "unexpected preview pod count")
        (status,) = matches[0]["status"]["containerStatuses"]
        require(
            status["ready"]
            and status["imageID"].endswith(
                p["images"]["controllerImage"].split("@")[1]
            ),
            "unexpected runtime",
        )
    print(
        output(
            "kubectl",
            "-n",
            ns,
            "exec",
            "-i",
            "deploy/arc-preview-controller",
            "--",
            "python3",
            "-B",
            "-",
            json.dumps(p),
            data=INSPECT,
        )
    )


INSPECT = """
import os,sys,json,http.client
from arc_lab.controller.storage import connect
p=json.loads(sys.argv[1])
assert os.environ["ARC_RELEASE"]==p["release"] and os.environ["ARC_GIT_STACK"]==p["stack"]
assert not json.loads(os.environ["ARC_GIT_PROJECTS"])
for name,key in (("SUBSCRIPTION","subscriptionImage"),("TRANSFER","workspaceTransferImage"),("CHECKS","checksImage")):
    assert os.environ["ARC_"+name+"_IMAGE"]==p["images"][key]
for path,auth,expected in [("/ready",False,200),("/",False,403),("/",True,200),("/api",True,200)]:
    conn=http.client.HTTPConnection("127.0.0.1",8080,timeout=4)
    headers={"Host":"preview.invalid"}
    if auth:
        headers["X-ARC-Upstream"]=os.environ["ARC_UPSTREAM"]
    conn.request("GET",path,headers=headers)
    response=conn.getresponse()
    assert response.status==expected
    if path=="/api":
        status=json.load(response)
        assert status["framework"]==p["release"] and status["fixtures"] is False
        print("Subscription profile",status["profile"]["status"],"repositories",len(status["repositories"]))
    else:
        response.read()
    conn.close()
print("Healthy preview",p["stack"],p["release"],"slots",os.environ["ARC_SUBSCRIPTION_SLOTS"])
with connect() as db:
    db.execute("BEGIN READ ONLY")
    for t in ["arc_campaign","arc_work","arc_usage"]:
        print(t,db.execute("select count(*) n from "+t).fetchone()["n"])
    db.rollback()
"""


def launch(directory, base, execute):
    source = json.loads(
        output(
            "kubectl",
            "-n",
            "argocd",
            "get",
            "applicationset",
            "arc-personal",
            "-o",
            "json",
        )
    )["spec"]["template"]["spec"]["source"]
    stack = "u" + secrets.token_hex(10)[:19]
    v = values(source, directory, base, stack)
    for key in IMAGES:
        rev = output(
            "skopeo",
            "inspect",
            "--no-tags",
            "--format",
            '{{index .Labels "org.opencontainers.image.revision"}}',
            "docker://" + v[key],
        )
        require(rev == v["release"], "mixed runtime revisions")
    raw = output(
        "helm",
        "template",
        "preview",
        str(ROOT / "deploy/stack"),
        "-n",
        f"arc-{stack}-controller",
        "-f",
        "-",
        data=json.dumps(v),
    )
    docs = list(scope(yaml.safe_load_all(raw), stack))
    spaces = [o for o in docs if o["kind"] == "Namespace"]
    resources = [o for o in docs if o["kind"] != "Namespace"]
    resources.sort(
        key=lambda o: {
            "ValidatingAdmissionPolicy": 0,
            "ValidatingAdmissionPolicyBinding": 1,
            "Cluster": 3,
            "Deployment": 4,
        }.get(o["kind"], 2)
    )
    create(spaces, dry=True)
    print(stack, v["release"], len(docs), "objects", flush=True)
    if not execute:
        return
    with (directory / "preview.json").open("x") as f:
        json.dump(
            {
                "stack": stack,
                "release": v["release"],
                "base": base,
                "images": {k: v[k] for k in IMAGES},
            },
            f,
        )
    create(spaces)
    create(resources, dry=True)
    with sqlite3.connect(":memory:") as db:
        creds = material(
            db,
            Fernet(Fernet.generate_key()),
            SimpleNamespace(active=True, stack=stack, uid="preview"),
        )
    create(creds["objects"], sensitive=True)
    create([o for o in resources if o["kind"] != "Deployment"])
    output(
        "kubectl",
        "-n",
        f"arc-{stack}-controller",
        "wait",
        "--for=condition=Ready",
        "cluster.postgresql.cnpg.io/arc-state",
        "--timeout=300s",
    )
    create([o for o in resources if o["kind"] == "Deployment"])
    for name in DEPLOYS.values():
        print(
            output(
                "kubectl",
                "-n",
                f"arc-{stack}-controller",
                "rollout",
                "status",
                "deployment/" + name,
                "--timeout=300s",
            )
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--base")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--create", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        check(args.directory)
    else:
        if not args.base:
            parser.error("provide the deployed --base SHA")
        launch(args.directory, args.base, args.create)
        if args.create:
            check(args.directory)
