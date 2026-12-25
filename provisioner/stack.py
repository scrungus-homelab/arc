"""Render a personal stack from platform-owned release pins and a reserved ID."""
from dataclasses import dataclass
import ipaddress
import json
from pathlib import Path
import re
import secrets
import subprocess

from .planner import Binding, validate

CHART = Path(__file__).resolve().parents[1] / "deploy" / "stack"
IMAGES = {"controllerImage": "controller", "subscriptionImage": "subscription",
          "workspaceTransferImage": "transfer", "checksImage": "evaluator"}


@dataclass(frozen=True)
class Stack:
    namespaces: tuple[str, ...]
    policies: tuple[dict, ...]
    workloads: tuple[dict, ...]

    def credentials(self):
        """Call once for a new installation. Store all certificates together."""
        from .certificates import bundle
        yield from bundle(self.namespaces, pairing=True)
        yield dict(apiVersion="v1",kind="Secret",
                   metadata=dict(name="arc-upstream",namespace=self.namespaces[0]),
                   stringData=dict(secret=secrets.token_urlsafe(48)))


def render(binding: Binding, pins, *, origin, registry, management, peers, git_ca):
    import yaml
    validate(binding)
    if not binding.active or not re.fullmatch(r"u[a-f0-9]{19}", binding.stack):
        raise ValueError("active regular reservation required")
    if set(pins) != {"release", *IMAGES} or not re.fullmatch("[a-f0-9]{40}", pins["release"]):
        raise ValueError("approved release pins required")
    for field, role in IMAGES.items():
        if not re.fullmatch(re.escape(f"{registry}/arc/{role}@sha256:") + "[a-f0-9]{64}", pins[field]):
            raise ValueError("unapproved image")
    endpoints = [ipaddress.ip_network(peer) for peer in peers]
    if not endpoints or any(p.num_addresses != 1 or not p.is_private or p.is_loopback
                            or p.is_link_local or p.is_reserved or p.is_unspecified
                            for p in endpoints):
        raise ValueError("private API endpoints required")
    if not re.fullmatch("[a-z][a-z0-9-]{0,61}[a-z0-9]", management):
        raise ValueError("invalid management namespace")
    prefix = "arc-" + binding.stack
    namespaces = tuple(prefix + "-" + role for role in ("controller","inference","evaluation"))
    values = dict(pins, enabled=True, routed=True, personalID=binding.stack,
                  automated=True, gitCA=git_ca, subscriptionDispatch=True, deviceLogin=True, apiPeers=list(map(str,endpoints)),
                  origin=origin, registry=registry, managementNamespace=management)
    out = subprocess.check_output(["helm","template","arc",str(CHART),"-n",namespaces[0],
                                   "-f","-"], input=json.dumps(values).encode(),timeout=30)
    policies, workloads, seen = [], [], set()
    for obj in yaml.safe_load_all(out):
        if obj is None:
            continue
        kind, meta = obj["kind"], obj["metadata"]
        name, ns = meta["name"], meta.get("namespace")
        key = kind, ns, name
        if key in seen:
            raise ValueError("duplicate object")
        seen.add(key)
        if kind == "Namespace" and name in namespaces and not ns:
            continue
        if kind in ("ValidatingAdmissionPolicy", "ValidatingAdmissionPolicyBinding"):
            if ns or not name.startswith(prefix + "-"):
                raise ValueError("foreign policy")
            policies.append(obj)
        elif ns in namespaces and kind in {
            "Deployment", "Service", "NetworkPolicy", "Role", "RoleBinding", "Cluster",
            "PersistentVolumeClaim", "ServiceAccount", "ResourceQuota", "LimitRange"
        }:
            workloads.append(obj)
        else:
            raise ValueError("unexpected resource " + kind)
    expected = {("ValidatingAdmissionPolicy" + suffix, None, prefix + "-" + purpose)
                for purpose in ("claims", "subscription-jobs", "subscription-pods")
                for suffix in ("", "Binding")}
    expected.update({("Deployment", namespaces[0], "arc-controller"),
                     ("Cluster", namespaces[0], "arc-state"),
                     ("PersistentVolumeClaim", namespaces[1], "subscription-profile")})
    if not expected <= seen:
        raise ValueError("incomplete release")
    ns_objects = [dict(apiVersion="v1",kind="Namespace",metadata=dict(
        name=ns,labels={"pod-security.kubernetes.io/enforce":"restricted",
                        "arc.io/stack":binding.stack})) for ns in namespaces]
    return Stack(namespaces, tuple(ns_objects+policies), tuple(workloads))
