"""A preview may fetch exactly one opted-in repository for a bounded time."""

import hashlib
import hmac
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from arc_lab.controller.repository import app_connection
from provisioner.git_reads import (
    DISCOVER,
    FETCH,
    PUSH,
    WRITE_INFO,
    authorize,
    automatic_grant,
)


class PreviewGrant(unittest.TestCase):
    def setUp(self):
        self.stack = "u" + "a" * 19
        self.source = "u" + "b" * 19
        self.env = self.enterContext(
            patch.dict(
                os.environ,
                ARC_UPSTREAM="p" * 32,
                ARC_GIT_STACK=self.stack,
                ARC_PAIRING_REQUIRED="1",
                ARC_GIT_CA="ca",
                ARC_GIT_PROJECTS="{}",
            )
        )
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "grant.json"
        self.target = {
            "owner": 9,
            "installation": 2,
            "repository": 77,
            "full_name": "demo/project",
        }
        self.route = {
            "ID": self.source,
            "Source": True,
            "Ready": True,
            "Subject": "uid",
            "GitHub": 9,
            "GitRead": "f" * 64,
        }
        self.routes = {"Issued": 100, "Routes": [self.route]}
        self.entry = {"state": "ready", "targets": {"77": self.target}}
        self.inventory = {"issued": 100, "users": {"uid": self.entry}}
        url, self.auth = app_connection(
            "campaign", "demo/project", {"id": "77", "repository": "demo/project"}
        )
        self.base = urlsplit(url).path + "/"
        self.grant = {
            "issued": 100,
            "expires": 150,
            "source": self.source,
            "preview": self.stack,
            "verifier": hashlib.sha256(self.auth.encode()).hexdigest(),
            "target": self.target.copy(),
        }
        self.write()

    def write(self, **updates):
        self.path.write_text(json.dumps({**self.grant, **updates}))

    def select(
        self,
        *,
        method="POST",
        operation=FETCH,
        base=None,
        auth=None,
        now=100,
        reserved=(),
    ):
        return authorize(
            (base or self.base) + operation,
            method,
            auth or self.auth,
            self.routes,
            self.inventory,
            reserved,
            now,
            grants=self.root,
        )

    def test_only_approved_git_reads(self):
        self.assertEqual(self.select()[0].repository, 77)
        self.assertEqual(self.select(method="GET", operation=DISCOVER)[1], DISCOVER)
        for kwargs in (
            {"operation": PUSH},
            {"operation": "draft"},
            {"operation": "accepted"},
            {"method": "GET", "operation": WRITE_INFO},
            {"method": "GET"},
            {"auth": "Bearer " + "a" * 64},
            {"reserved": ["demo/project"]},
            {"base": self.base.replace(self.stack, "u" + "c" * 19)},
            {"base": self.base.replace("77", "78")},
            {"base": self.base.replace("project", "other")},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(PermissionError):
                self.select(**kwargs)
        with self.assertRaises((ValueError, PermissionError)):
            automatic_grant(
                self.base + "accepted",
                self.auth,
                b"{}",
                self.routes,
                self.inventory,
                {"reserved": [], "products": []},
                100,
            )
        with self.assertRaises(PermissionError):
            authorize(
                self.base + FETCH,
                "POST",
                self.auth,
                self.routes,
                self.inventory,
                [],
                100,
            )

    def test_expiry_revocation_and_malformed_lease(self):
        self.assertEqual(self.select(now=149)[0].owner, 9)
        for now in (99, 150):
            with self.assertRaises(PermissionError):
                self.select(now=now)
        for fields in (
            {"expires": 3701},
            {"expires": "120"},
            {"source": "owner"},
            {"source": self.stack},
            {"verifier": 0},
            {"target": {}},
            {"target": {**self.target, "installation": 13}},
        ):
            self.write(**fields)
            with self.subTest(fields=fields), self.assertRaises(PermissionError):
                self.select()
        self.path.write_text("invalid")
        with self.assertRaises(PermissionError):
            self.select()
        self.path.unlink()
        with self.assertRaises(PermissionError):
            self.select()

    def test_active_binding_required_every_time(self):
        for obj, fields in (
            (self.entry, {"state": "restricted"}),
            (self.entry, {"targets": {}}),
            (self.inventory, {"issued": 0}),
            (self.routes, {"Issued": 0}),
            (self.route, {"Ready": False}),
            (self.route, {"GitHub": 5}),
            (self.target, {"installation": 4}),
            (self.target, {"owner": 4}),
            (self.target, {"full_name": "demo/moved"}),
        ):
            self.select()
            with patch.dict(obj, fields), self.assertRaises(PermissionError):
                self.select()
        self.routes["Routes"].append(
            {**self.route, "ID": self.stack, "Subject": "someone", "GitHub": 22}
        )
        with self.assertRaises(PermissionError):
            self.select()

    def test_operator_checks_live_preview_and_target(self):
        from types import SimpleNamespace

        from tools import preview_git_read

        (self.root / "preview.json").write_text(
            json.dumps({"stack": self.stack, "release": "f" * 40})
        )
        args = SimpleNamespace(
            directory=self.root,
            source=self.source,
            repository="demo/project",
            owner_id=9,
            repository_id=77,
            seconds=60,
        )
        ns = {
            "metadata": {"labels": {"arc.io/preview": self.stack}},
            "status": {"phase": "Active"},
        }
        with (
            patch.object(
                preview_git_read,
                "kubectl",
                side_effect=[
                    json.dumps(ns),
                    json.dumps(self.target),
                    self.grant["verifier"],
                ],
            ),
            patch("time.time", return_value=100),
        ):
            secret = preview_git_read.prepare(args)
        self.assertTrue(secret["immutable"])
        self.assertNotIn(self.auth, json.dumps(secret))
        self.path.write_text(secret["stringData"]["grant.json"])
        self.assertEqual(self.select()[0].repository, 77)
        for param in ("owner_id", "repository_id"):
            with (
                patch.object(
                    preview_git_read,
                    "kubectl",
                    side_effect=[
                        json.dumps(ns),
                        json.dumps(
                            {
                                **self.target,
                                "owner" if param == "owner_id" else "repository": 42,
                            }
                        ),
                    ],
                ),
                self.assertRaises(ValueError),
            ):
                preview_git_read.prepare(args)
        ns["metadata"]["labels"].clear()
        with (
            patch.object(preview_git_read, "kubectl", return_value=json.dumps(ns)),
            self.assertRaises(ValueError),
        ):
            preview_git_read.prepare(args)

    def test_no_lease_for_a_known_route_or_other_repo(self):
        self.write()
        # Even a valid verifier for the preview cannot change the enrolled target.
        original = self.entry["targets"]["77"]
        self.entry["targets"]["78"] = {
            **original,
            "repository": 78,
            "full_name": "demo/other",
        }
        with self.assertRaises(PermissionError):
            self.select(base=self.base.replace("77/demo/project", "78/demo/other"))
        source_auth = (
            "Bearer "
            + hmac.digest(
                bytes.fromhex(self.route["GitRead"]),
                f"{self.source}/77/demo/project".encode(),
                "sha256",
            ).hex()
        )
        self.path.write_text("invalid")
        self.assertEqual(
            self.select(
                base=self.base.replace(self.stack, self.source), auth=source_auth
            )[0].repository,
            77,
        )
