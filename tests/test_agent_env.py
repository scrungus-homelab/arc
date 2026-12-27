import base64
import json
import os
import unittest
import uuid
from unittest.mock import patch

from arc_lab.controller import secret_filter


class Filter(unittest.TestCase):
    def test_disclosure(self):
        values = {"EXAMPLE_TOKEN": "canary-123"}
        self.assertTrue(secret_filter.contains([{"output": "echo canary-123"}], values))
        self.assertTrue(
            secret_filter.contains(
                {"a": base64.b64encode(b"xcanary-123").decode()}, values, binary=True
            )
        )
        self.assertFalse(secret_filter.contains({"log": "EXAMPLE_TOKEN"}, values))


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Environment(unittest.TestCase):
    def setUp(self):
        from arc_lab.controller import agent_env, storage

        self.env = agent_env
        self.enterContext(
            patch.dict(
                os.environ,
                ARC_ROUTED="1",
                ARC_ENV_KEY_V1="11" * 32,
                ARC_MCP_HOST="arc-tools.test.svc",
            )
        )
        schema = "test_" + uuid.uuid4().hex
        db = self.db = storage.connect()
        self.addCleanup(db.close)
        db.execute("CREATE SCHEMA " + schema)
        self.addCleanup(db.execute, "DROP SCHEMA " + schema + " CASCADE")
        db.execute("SET search_path TO " + schema)
        storage.migrate(db)
        storage.migrate(db)
        for name in ("weather", "other"):
            db.execute(
                """INSERT INTO arc_campaign(name,repository,package,mode,config,budget,ceiling,spent)
                VALUES(%s,%s,'test','subscription','{}',100,100,0)""",
                (name, name),
            )

    def test_lifecycle(self):
        from cryptography.exceptions import InvalidTag

        value = "weather-mock-$HOME-\n-☁"
        db, env = self.db, self.env

        def create():
            return env.command(
                db, dict(action="create", name="WEATHER_API_KEY", value=value)
            )

        before = create()
        self.assertNotIn("weather-mock", json.dumps(before))
        self.assertNotIn(
            b"weather-mock",
            bytes(db.execute("SELECT sealed FROM arc_secret").fetchone()["sealed"]),
        )
        (row,) = before["secrets"]
        ref = {k: row[k] for k in ("id", "version")}
        with db.transaction():
            env.bind(db, "weather", [ref])
        self.assertEqual(env.resolve(db, "weather"), {"WEATHER_API_KEY": value})
        self.assertEqual(env.resolve(db, "other"), {})
        with (
            patch.dict(os.environ, ARC_MCP_HOST="other.svc"),
            self.assertRaises(InvalidTag),
        ):
            env.resolve(db, "weather")
        with self.assertRaises(ValueError):
            env.command(db, dict(action="delete", **ref))
        with db.transaction():
            env.bind(db, "weather", [])
        env.command(db, dict(action="replace", value="next", **ref))
        with self.assertRaises(ValueError), db.transaction():
            env.bind(db, "weather", [ref])
        ref["version"] = 2
        env.command(db, dict(action="delete", **ref))
        self.assertNotEqual(create()["secrets"][0]["id"], ref["id"])
        self.assertEqual(env.resolve(db, "weather"), {})

    def test_chat_source_scope(self):
        from arc_lab.controller import source_access as access

        self.enterContext(patch.dict(os.environ, ARC_GIT_STACK="owner"))
        db = self.db
        status = dict(
            BackendState="Running",
            Peer={
                "node": dict(ID="one", InNetworkMap=True, TailscaleIPs=["100.85.2.3"])
            },
        )
        key = self.env.command(
            db, dict(action="create", name="READER", value="fake-credential")
        )["secrets"][0]
        thread = uuid.uuid4()
        request = uuid.uuid4()
        db.execute(
            """INSERT INTO arc_chat(id,audience,campaign,repository,binding,revision)
            VALUES (%s,'owner','weather','weather','weather','v1')""",
            (thread,),
        )
        body = "Use READER to connect to 100.85.2.3 on port 5432, inspect prices."
        db.execute(
            """INSERT INTO arc_message(request,thread,kind,body,objective,state,answer,receipt)
            VALUES (%s,%s,'question','Explain this','test','answered',%s,'{}')""",
            (request, thread, body),
        )
        with self.assertRaises(PermissionError):
            access.bind(db, "weather", request, status)
        db.execute("UPDATE arc_message SET body=%s,state='unknown'", (body,))
        with self.assertRaises(PermissionError):
            access.bind(db, "weather", request, status)
        db.execute("UPDATE arc_message SET state='answered', tokens=3")
        with self.assertRaises(PermissionError):
            access.bind(db, "weather", request, status)
        db.execute(
            """INSERT INTO arc_usage VALUES ('weather',%s,'chat',3,'{}')""",
            ("chat:" + str(request),),
        )
        grant = access.bind(db, "weather", request, status)
        self.assertNotIn("fake-credential", repr(grant))
        self.assertEqual(
            access.reader_values(db, grant, status), {"READER": "fake-credential"}
        )
        self.assertEqual(self.env.resolve(db, "weather"), {})
        with self.assertRaises(PermissionError):
            access.bind(db, "other", request, status)
        with patch.dict(os.environ, ARC_GIT_STACK="u" + "f" * 19):
            with self.assertRaises(PermissionError):
                access.reader_values(db, grant, status)
        self.env.command(
            db,
            dict(
                action="replace",
                id=key["id"],
                version=key["version"],
                value="new-value",
            ),
        )
        with self.assertRaises(PermissionError):
            access.reader_values(db, grant, status)

    def test_names(self):
        for name in (
            "ARC_SECRET",
            "BASH_ENV",
            "OPENAI_API_KEY",
            "PATH",
            "HTTPS_PROXY",
            "LD_PRELOAD",
            "GIT_CONFIG",
            "CODEX_HOME",
            "PYTHONPATH",
            "x",
            "X=2",
            "A\n",
            "NODE_OPTIONS",
        ):
            self.assertFalse(self.env.valid(name), name)


class Egress(unittest.TestCase):
    def test_scope(self):
        from arc_lab.controller import egress

        host = "api.example.com"
        for bad in (
            "*.example.com",
            "localhost",
            "127.0.0.1",
            "api.lab",
            "api.local",
            "https://x.com",
            "x.org:443",
            "x.com\n",
            "x.a.internal",
        ):
            with self.assertRaises(ValueError):
                egress.validate([bad])
        with patch.dict(os.environ, ARC_EGRESS_KEY="10" * 32):
            token = egress.ticket([host], uuid.uuid4())
            header = "Basic " + base64.b64encode(("arc:" + token).encode()).decode()
            self.assertTrue(egress.allows(host, header))
            self.assertFalse(egress.allows("other.example.com", header))
            self.assertFalse(egress.allows(host, header[:-3] + "012"))
            with patch("time.time", return_value=10**11):
                self.assertFalse(egress.allows(host, header))
            with patch.dict(os.environ, ARC_EGRESS_KEY="20" * 32):
                self.assertFalse(egress.allows(host, header))

    def test_proxy_checks_host_address_and_port_before_connect(self):
        import io
        from unittest.mock import Mock
        from arc_lab.controller import egress, proxy

        host = "api.example.com"
        with patch.dict(os.environ, ARC_EGRESS_KEY="10" * 32):
            token = egress.ticket([host], uuid.uuid4())
            auth = base64.b64encode(("arc:" + token).encode())

        def attempt(target, ip, key="10" * 32):
            tunnel = object.__new__(proxy.Tunnel)
            tunnel.request = Mock()
            tunnel.rfile = io.BytesIO(
                f"CONNECT {target} HTTP/1.1\r\nProxy-Authorization: Basic ".encode()
                + auth
                + b"\r\n\r\n"
            )
            with (
                patch.dict(os.environ, ARC_EGRESS_KEY=key),
                patch("socket.gethostbyname", return_value=ip),
                patch("socket.create_connection", side_effect=OSError) as connect,
            ):
                tunnel.handle()
                return connect.call_args

        for ip in (
            "127.0.0.1",
            "10.0.0.1",
            "169.254.169.254",
            "100.64.0.1",
            "224.0.0.1",
        ):
            self.assertIsNone(attempt(host + ":443", ip))
        self.assertIsNone(attempt(host + ":80", "8.8.8.8"))
        self.assertIsNone(attempt("other.example.com:443", "8.8.8.8"))
        self.assertIsNone(attempt(host + ":443", "8.8.8.8", key="11" * 32))
        self.assertEqual(attempt(host + ":443", "8.8.8.8").args, (("8.8.8.8", 443),))
