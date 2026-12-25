"""Exercise the protected HTTP routes without starting a scheduler."""

import http.client
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import test_controller as base


class Endpoint(unittest.TestCase):
    def setUp(self):
        from arc_lab.controller import server

        self.server = server
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.http.origin = "https://arc.lab"
        thread = threading.Thread(target=self.http.serve_forever, args=(0.02,))
        thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.http.shutdown)

    def request(self, path, status=200, method="GET", **headers):
        client = http.client.HTTPConnection(*self.http.server_address, timeout=5)
        try:
            client.request(method, path, headers={"Host": "arc.lab", **headers})
            response = client.getresponse()
            body = response.read()
            self.assertEqual(response.status, status, path)
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
            return response.headers, body
        finally:
            client.close()

    @patch.dict(os.environ, ARC_ROUTED="1", ARC_UPSTREAM="a" * 32)
    def test_routed(self):
        for path in ["/", "/assets/main.js", "/api"]:
            self.request(path, 403)
            self.request(path, 403, **{"X-ARC-Upstream": "b" * 32})
        self.request("/favicon.ico", 204, **{"X-ARC-Upstream": "a" * 32})

    def test_protection_and_parameters(self):
        with patch.object(self.server, "connect", side_effect=AssertionError):
            for path in ["/", "/assets/main-12345678.js", "/topology?campaign=a"]:
                self.request(path, 403, Host="other")
                self.http.health_only = True
                self.request(path, 403)
                self.http.health_only = False
            self.request("/topology", 403, "POST")
            for query in [
                "",
                "campaign=",
                "campaign=a&campaign=b",
                "campaign=%00",
                "q=a",
            ]:
                self.request("/topology?" + query, 400)

    def test_assets(self):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            root = Path(tmp).resolve()
            local = root / "frontend" / "dist"
            packaged = root / "controller" / "dist"
            assets = local / "assets"
            assets.mkdir(parents=True)
            (local / "index.html").write_bytes(b"local")
            (assets / "secret.js").symlink_to(root / "private")
            (root / "private").write_bytes(b"private")
            with patch.object(self.server, "LOCAL", local), patch.object(
                self.server, "PACKAGED", packaged
            ):
                headers, body = self.request("/?campaign=demo")
                self.assertEqual(body, b"local")
                self.assertIn("no-cache", headers["Cache-Control"])
                self.assertIn("worker-src 'self'", headers["Content-Security-Policy"])
                for ext, mime in [
                    ("woff2", "font/woff2"),
                    ("js", "text/javascript; charset=utf-8"),
                    ("css", "text/css; charset=utf-8"),
                ]:
                    name = "file-abc12345." + ext
                    (assets / name).write_bytes(b"content")
                    path = "/assets/" + name
                    headers, body = self.request(path)
                    self.assertEqual(body, b"content")
                    self.assertEqual(headers["Content-Type"], mime)
                    self.assertIn("immutable", headers["Cache-Control"])
                    self.assertEqual(self.request(path, method="HEAD")[1], b"")
                    self.assertEqual(
                        self.request(path, 304, **{"If-None-Match": headers["ETag"]})[
                            1
                        ],
                        b"",
                    )
                for suffix in [
                    "../index.html",
                    "secret.js",
                    "%2e%2e/private",
                    "missing.js",
                    "file.js.map",
                ]:
                    self.request("/assets/" + suffix, 404)
                packaged.mkdir(parents=True)
                (packaged / "index.html").write_bytes(b"built")
                self.assertEqual(self.request("/index.html")[1], b"built")


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Topology(unittest.TestCase):
    connection = base.Controller.connection
    change = base.Controller.change
    request = Endpoint.request
    path = "/topology?campaign=demo"

    def setUp(self):
        from arc_lab.controller import graph, topology

        self.graph, self.topology = graph, topology
        base.Controller.setUp(self)
        self.change("create")
        self.change("create", name="other")
        Endpoint.setUp(self)
        self.enterContext(patch.object(self.server, "connect", self.connection))

    def node(self, campaign="demo"):
        return self.graph.node(
            self.db, campaign, "question", "private", "private", author="test"
        )

    def test_snapshot(self):
        self.request("/topology?campaign=unknown", 404)
        self.node("other")
        self.assertEqual(
            json.loads(self.request(self.path)[1]),
            dict(campaign="demo", version=1, nodes=[], edges=[], truncated=False, roles=[]),
        )
        a, b, c, d = [self.node() for _ in range(4)]
        for source, target in [(a, b), (b, a), (c, b)]:
            self.graph.edge(self.db, "demo", source, target, "tests")
        key = self.graph.add(
            self.db, "demo", dict(kind="investigation", title="private"), "operator"
        )
        control = self.graph.node(self.db, "demo", "control", "pause", "pause", author="operator")
        self.graph.edge(self.db, "demo", control, key, "controls")
        headers, body = self.request(self.path)
        data = json.loads(body)
        self.assertNotIn(b"private", body)
        self.assertEqual({n["id"] for n in data["nodes"]}, {a, b, c, d, key})
        self.assertEqual(
            data["edges"],
            [
                dict(source=x, target=y, relation="tests")
                for x, y in [(c, b), (b, a), (a, b)]
            ],
        )
        self.assertFalse(any(n["active"] for n in data["nodes"]))
        conditional = {"If-None-Match": "W/" + headers["ETag"]}
        self.assertEqual(self.request(self.path, 304, **conditional)[1], b"")
        self.db.execute("UPDATE arc_frontier SET status='active' WHERE id=%s", (key,))
        updated, body = self.request(self.path, **conditional)
        self.assertNotEqual(headers["ETag"], updated["ETag"])
        self.assertEqual(
            json.loads(body)["nodes"][0],
            dict(id=key, kind="investigation", status="recorded", active=True),
        )

    def test_caps(self):
        a, b, c = [self.node() for _ in range(3)]
        for source, target in [(a, b), (b, c), (c, b)]:
            self.graph.edge(self.db, "demo", source, target, "tests")
        for nodes, edges, truncated, count in [
            (3, 3, False, 3),
            (3, 2, True, 2),
            (2, 3, True, 2),
        ]:
            with patch.multiple(self.topology, NODE_LIMIT=nodes, EDGE_LIMIT=edges):
                data = json.loads(self.request(self.path)[1])
                ids = {n["id"] for n in data["nodes"]}
                self.assertEqual(len(ids), nodes)
                self.assertEqual(data["truncated"], truncated)
                self.assertEqual(len(data["edges"]), count)
                for edge in data["edges"]:
                    self.assertTrue({edge["source"], edge["target"]} <= ids)
