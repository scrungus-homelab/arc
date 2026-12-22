import unittest
from email.message import Message
from types import SimpleNamespace


class Boundary(unittest.TestCase):
    def test_tailnet_tcp_peer(self):
        from arc_lab.controller.server import PrivateHTTPS
        for ip in ["127.0.0.1", "10.42.0.1", "192.168.0.67", "100.128.0.1", "::1"]:
            self.assertFalse(PrivateHTTPS.verify_request(PrivateHTTPS, None, (ip, 0)))
        self.assertTrue(PrivateHTTPS.verify_request(PrivateHTTPS, None, ("100.72.1.2", 0)))

    def test_host_and_plaintext(self):
        from arc_lab.controller.server import Handler
        req = SimpleNamespace(server=SimpleNamespace(origin="https://arc.lab:4443"), headers=Message())
        req.headers["X-Forwarded-Host"] = "arc.lab:4443"
        self.assertFalse(Handler.allowed(req))
        req.headers["Host"] = "arc.lab:4443"
        self.assertTrue(Handler.allowed(req))
        req.server.health_only = True
        self.assertFalse(Handler.allowed(req))
        req.server.health_only = False
        req.headers["Host"] = "arc.lab:4443"
        self.assertFalse(Handler.allowed(req))

    def test_dashboard_links(self):
        import http.client
        import threading
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from http.server import ThreadingHTTPServer
        from arc_lab.controller.server import Handler

        # Exercise packaged asset serving without requiring Node.
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        bundle = root / "dist"
        assets = bundle / "assets"
        assets.mkdir(parents=True)
        (bundle / "index.html").write_text("<html></html>")
        (assets / "app-1234abcd.js").write_text("export {}")
        (assets / "style-1234abcd.css").write_text("body {}")
        (assets / "mono-1234abcd.woff2").write_bytes(b"wOF2")
        (assets / "private.js.map").write_text("{}")
        (assets / "index.html").write_text("nested")
        (root / "outside.js").write_text("outside")
        (assets / "outside.js").symlink_to(root / "outside.js")
        self.enterContext(patch("arc_lab.controller.server.PACKAGED", bundle))
        self.enterContext(patch("arc_lab.controller.server.LOCAL", root / "missing"))

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.origin = "https://arc.lab"
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for path, expected in [
                    ("/", 200), ("/?utm_source=chatgpt.com", 200),
                    ("/index.html?refresh", 200), ("/app.js?v=2", 404),
                    ("/assets/app-1234abcd.js?v=2", 200),
                    ("/assets/style-1234abcd.css?x", 200),
                    ("/assets/mono-1234abcd.woff2", 200),
                    ("/assets/private.js.map", 404),
                    ("/assets/index.html", 404),
                    ("/assets/outside.js", 404),
                    ("/assets/../index.html", 404),
                    ("/style.css?x", 404), ("/favicon.ico", 204),
                    ("/unknown?x", 404),
                ]:
                    for method in ["GET", "HEAD"]:
                        client = http.client.HTTPConnection(*server.server_address, timeout=3)
                        try:
                            client.request(method, path, headers={"Host": "arc.lab"})
                            response = client.getresponse()
                            self.assertEqual(response.status, expected, (method, path))
                            if expected == 200:
                                asset = path.startswith("/assets/")
                                cache = "private, max-age=31536000, immutable" if asset else "private, no-cache"
                                self.assertEqual(response.getheader("Cache-Control"), cache)
                                self.assertTrue(response.getheader("ETag"))
                                ext = Path(path.split("?")[0]).suffix
                                mime = {".js": "text/javascript", ".css": "text/css",
                                        ".woff2": "font/woff2"}.get(ext, "text/html")
                                self.assertEqual(response.headers.get_content_type(), mime)
                            body = response.read()
                            if method == "HEAD":
                                self.assertEqual(body, b"")
                            elif expected == 200:
                                self.assertTrue(body)
                        finally:
                            client.close()
            finally:
                server.shutdown()
                thread.join()
