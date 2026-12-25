import hmac
import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from arc_lab.controller.repository import app_connection
from provisioner.git_reads import (
    DISCOVER,
    FETCH,
    PUSH,
    authorize,
    check_push,
    owner_target,
)


class GitReads(unittest.TestCase):
    def setUp(self):
        self.stack = "u" + "a" * 19
        self.key = hmac.digest(b"s" * 32, b"arc-git-read-v1", "sha256")
        self.project = dict(repository="demo/project", id="77")
        env = patch.dict(
            os.environ,
            ARC_UPSTREAM="s" * 32,
            ARC_GIT_STACK=self.stack,
            ARC_PAIRING_REQUIRED="1",
            ARC_GIT_CA="ca",
            ARC_GIT_PROJECTS="{}",
        )
        env.start()
        self.addCleanup(env.stop)

    def test_personal_scope(self):
        route = dict(
            ID=self.stack,
            Source=True,
            Ready=True,
            Subject="uid",
            GitHub=9,
            GitRead=self.key.hex(),
        )
        target = dict(owner=9, installation=2, repository=77, full_name="demo/project")
        entry = dict(state="ready", targets={"77": target})
        routes = dict(Issued=100, Routes=[route])
        inventory = dict(issued=100, users={"uid": entry})
        remote, auth = app_connection("project", "demo/project", self.project)

        def select(op=FETCH, credential=auth, now=100):
            return authorize(
                urlsplit(remote).path + "/" + op,
                "GET" if op == DISCOVER else "POST",
                credential,
                routes,
                inventory,
                [],
                now,
            )

        from provisioner.git_reads import automatic_grant
        path=urlsplit(remote).path+"/accepted"
        body=json.dumps(dict(campaign="test",owner="9",installation="2",policy="b"*64,
            main="a"*40, stamp="2026-01-01T00:00:00")).encode()
        signature="100."+hmac.digest(self.key,b"arc-accepted-v1:100"+path.encode()+body,"sha256").hex()
        def grant(payload=body,credential=signature,now=100,products=None):
            return automatic_grant(path,credential,payload,routes,inventory,
                dict(products=products or [],reserved=[]),now)
        self.assertEqual(grant()[0]["products"][0]["target"],target)
        for fields in (dict(payload=body+b" "),dict(credential=auth),dict(now=191),
                       dict(products=[dict(target=target)])):
            with self.assertRaises((PermissionError,ValueError)):
                grant(**fields)
        self.assertEqual(select()[0].repository, 77)
        self.assertEqual(select(DISCOVER)[1], DISCOVER)
        with self.assertRaises(PermissionError):
            select(PUSH)
        with self.assertRaises(PermissionError):
            select(credential=auth + "0")
        with self.assertRaises(PermissionError):
            select(now=190)
        target["owner"] = 8
        with self.assertRaises(PermissionError):
            select()
        with self.assertRaises(ValueError):
            app_connection("project", "demo/other", self.project)

    def test_owner_scope(self):
        projects = {"project": dict(self.project, owner=9, installation=2)}
        os.environ.update(ARC_GIT_STACK="owner", ARC_GIT_PROJECTS=json.dumps(projects))
        remote, auth = app_connection("project", "demo/project")
        path = urlsplit(remote).path + "/"
        self.assertEqual(
            owner_target(path + PUSH, "POST", auth, projects, self.key)[1], PUSH
        )
        with self.assertRaises(PermissionError):
            owner_target(path + "draft", "POST", auth, projects, self.key)

        def packet(ref):
            line = (
                b"a" * 40
                + b" "
                + b"b" * 40
                + b" refs/heads/"
                + ref
                + b"\0 report-status\n"
            )
            return b"%04x" % (len(line) + 4) + line

        check_push(packet(b"arc/research") + b"0000")
        with self.assertRaises(PermissionError):
            check_push(packet(b"main") + b"0000")
        with self.assertRaises(PermissionError):
            check_push(packet(b"arc/research") + packet(b"main") + b"0000")
