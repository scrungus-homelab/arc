"""Trusted host worker. Keep build contexts, registry publication and admission separate."""

from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from arc_lab.environment_recipe import recipe, package
from .packages import materialize
from .builder import Archive, compose
from .provision import verify

REPO = "registry.lab/arc/subscription"
PREFIX = "environments.arc.lab/"
HEX = r"[0-9a-f]{64}"


def run(*args, data=None, timeout=30):
    return subprocess.check_output(args, input=data, timeout=timeout)


def remote(image):
    raw = run("skopeo", "inspect", "--raw", "docker://" + image)
    if sha256(raw).hexdigest() != image.split("@sha256:")[1]:
        raise ValueError("registry digest mismatch")
    return json.loads(raw)["config"]["digest"]


def publish(image, key):
    """Compare the registry's immutable config digest to the tested image ID."""
    if not re.fullmatch(HEX, image) or not re.fullmatch(HEX, key):
        raise ValueError("invalid publication identity")
    with tempfile.TemporaryDirectory() as d:
        output = Path(d) / "digest"
        run(
            "podman",
            "push",
            "--quiet",
            "--digestfile",
            str(output),
            image,
            "docker://" + REPO + ":env-" + key,
            timeout=240,
        )
        digest = output.read_text().strip()
        if (
            not re.fullmatch("sha256:" + HEX, digest)
            or remote(REPO + "@" + digest) != "sha256:" + image
        ):
            raise ValueError("unverified registry manifest")
        return digest.split(":")[1]


def receipt(root, namespace, campaign, key):
    if not re.fullmatch(HEX, key):
        raise ValueError("bad recipe")
    return root / "receipts" / namespace / sha256(campaign.encode()).hexdigest() / key


def reconcile(root, namespace, base, job, catalog, transition):
    stage = "resolving"
    try:
        tools = [Archive(**item) for item in job["inputs"]]
        if (
            job["base"] != base
            or recipe(base, tools) != job["recipe"]
            or any(
                t not in catalog
                and asdict(t)
                != asdict(
                    package(t.name + "@" + t.version) or Archive("invalid", "0", 0, "")
                )
                for t in tools
            )
        ):
            raise ValueError("not in trusted catalog")
        result = receipt(root, namespace, job["campaign"], job["recipe"])
        checks = sorted(t.name + "@" + t.version for t in tools)
        stage = transition(job, stage)
        if result.exists():
            digest = result.read_text()
            if not re.fullmatch(HEX, digest):
                raise ValueError("invalid publication receipt")
            remote(REPO + "@sha256:" + digest)
            stage = transition(job, stage)
        else:
            run("podman", "pull", "--quiet", base, timeout=120)
            inputs = materialize(root, base, tools)
            with compose(base, inputs) as image:
                stage = transition(job, stage)
                for t, _ in inputs:
                    verify(image, t)
                digest = publish(image, job["recipe"])
                result.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    mode="w", dir=result.parent, delete=False
                ) as tmp:
                    tmp.write(digest)
                os.replace(tmp.name, result)
        return transition(job, stage, manifest=digest, checks=checks)
    except (ValueError, subprocess.SubprocessError, OSError) as exc:
        print("Build failed", namespace, stage, type(exc).__name__, file=sys.stderr)
        return transition(
            job, stage, failure="verification" if stage == "verifying" else "fetch"
        )


def authorized(root, ns, base, requests):
    allowed = {}
    for name, row in requests.items():
        if not re.fullmatch(r"arc-(worker|mastermind)-[a-f0-9-]{36}", name):
            continue
        record = receipt(root, ns, row["campaign"], row["recipe"])
        if not record.is_file():
            continue
        digest = record.read_text()
        if not re.fullmatch(HEX, digest):
            continue
        expected = (
            re.escape(base + "|" + REPO + "@sha256:" + digest + "|")
            + HEX
            + r"\|w-([0-9a-f-]{36})\|o-\1"
        )
        if re.fullmatch(expected, row["binding"]):
            allowed[name] = row["binding"]
    return allowed


def rpc(ns, base, action, **args):
    return json.loads(
        run(
            "kubectl",
            "-n",
            ns,
            "exec",
            "-i",
            "deploy/arc-controller",
            "-c",
            "controller",
            "--",
            "python3",
            "-B",
            "-m",
            "arc_lab.controller.environment_bridge",
            data=json.dumps(dict(action=action, base=base, **args)).encode(),
        )
    )


def sync_grants(root, ns, base):
    wanted = authorized(root, ns, base, rpc(ns, base, "grants"))
    inference = ns.removesuffix("-controller") + "-inference"
    obj = json.loads(run("kubectl", "get", "namespace", inference, "-o", "json"))
    existing = {
        k.removeprefix(PREFIX): v
        for k, v in obj["metadata"].get("annotations", {}).items()
        if k.startswith(PREFIX)
    }
    if existing != wanted:
        # Keep grants until Pod/Job cleanup, including late finalizer updates.
        patch = {
            PREFIX + k: wanted.get(k)
            for k in existing.keys() | wanted.keys()
            if existing.get(k) != wanted.get(k)
        }
        run(
            "kubectl",
            "patch",
            "namespace",
            inference,
            "--type=merge",
            "-p",
            json.dumps(
                {
                    "metadata": {
                        "resourceVersion": obj["metadata"]["resourceVersion"],
                        "annotations": patch,
                    }
                }
            ),
        )
    if wanted:
        rpc(ns, base, "ack", grants=wanted)


def targets():
    pins = json.loads(
        run(
            "kubectl",
            "-n",
            "argocd",
            "get",
            "application",
            "arc-controller",
            "-o",
            "json",
        )
    )["spec"]["source"]["helm"]["valuesObject"]
    base = pins["subscriptionImage"]
    if not re.fullmatch(re.escape(REPO) + "@sha256:" + HEX, base):
        raise ValueError("invalid subscription pin")
    deployments = json.loads(run("kubectl", "get", "deployment", "-A", "-o", "json"))[
        "items"
    ]
    for d in deployments:
        ns = d["metadata"]["namespace"]
        if (
            not re.fullmatch(r"arc(-u[0-9a-f]{19})?-controller", ns)
            or d["metadata"]["name"] != "arc-controller"
            or not d["spec"].get("replicas", 1)
            or d["status"].get("updatedReplicas") != 1
            or d["status"].get("availableReplicas") != 1
        ):
            continue
        c = d["spec"]["template"]["spec"]["containers"][0]
        env = {v["name"]: v.get("value") for v in c["env"]}
        if (
            c["image"] == pins["controllerImage"]
            and env.get("ARC_SUBSCRIPTION_IMAGE") == base
        ):
            yield ns, base


def serve(root, mode):
    os.umask(0o077)
    while True:
        try:
            config = json.loads((root / "catalog.json").read_text())
            for ns, base in targets():
                try:
                    if mode == "grants":
                        sync_grants(root, ns, base)
                        continue
                    tools = [
                        Archive(**i)
                        for i in config["public"]
                        + config.get("private", {}).get(ns, [])
                    ]
                    rpc(
                        ns,
                        base,
                        "inventory",
                        tools=[asdict(t) for t in tools],
                        seeds=config.get("seeds", {}).get(ns, []),
                    )
                    job = rpc(ns, base, "claim")
                    if job:

                        def transition(job, stage, **kw):
                            return rpc(
                                ns, base, "transition", job=job, stage=stage, **kw
                            )

                        print(
                            ns,
                            job["build"],
                            reconcile(root, ns, base, job, tools, transition),
                            flush=True,
                        )
                except Exception as exc:
                    print(ns, mode, type(exc).__name__, file=sys.stderr)
        except Exception as exc:
            print(mode, type(exc).__name__, file=sys.stderr)
        time.sleep(6 if mode == "grants" else 25)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in ("grants", "build"):
        raise SystemExit("usage: service DIRECTORY grants|build")
    serve(Path(sys.argv[1]), sys.argv[2])
