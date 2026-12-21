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
        from http.server import ThreadingHTTPServer
        from arc_lab.controller.server import Handler

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.origin = "https://arc.lab"
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for path, expected in [
                    ("/", 200), ("/?utm_source=chatgpt.com", 200),
                    ("/index.html?refresh", 200), ("/app.js?v=2", 200),
                    ("/style.css?x", 200), ("/favicon.ico", 204),
                    ("/unknown?x", 404),
                ]:
                    for method in ["GET", "HEAD"]:
                        client = http.client.HTTPConnection(*server.server_address, timeout=3)
                        try:
                            client.request(method, path, headers={"Host": "arc.lab"})
                            response = client.getresponse()
                            self.assertEqual(response.status, expected, (method, path))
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
