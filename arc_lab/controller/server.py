"""Internal operator interface. Expose only behind a verified private network boundary."""

import json
import os
import signal
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psycopg

from .control import Coordinator, campaigns, change
from .storage import connect, migrate

STATIC = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css"}
TYPES = {"html": "text/html", "css": "text/css", "js": "text/javascript"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, payload, mime="application/json"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def allowed(self):
        return self.headers.get("Host") == self.server.origin.split("://", 1)[1]

    def do_GET(self):
        if self.path in ("/ready", "/health"):
            ready = time.monotonic() - self.server.tick < 30
            return self.send(200 if ready else 503, {"ready": ready})
        if not self.allowed():
            return self.send(403, {})
        if self.path in STATIC:
            p = Path(__file__).with_name(STATIC[self.path])
            return self.send(200, p.read_bytes(), TYPES[p.suffix[1:]])
        match = re.fullmatch("/receipts/([a-f0-9]{64})", self.path)
        if match:
            with connect() as db:
                row = db.execute("""SELECT u.receipt FROM arc_usage u
                    JOIN arc_work w ON w.operation::text=u.operation AND w.campaign=u.campaign
                    WHERE w.state='finished' AND w.evidence=%s AND u.role='fixture'""",
                    (match[1],)).fetchone()
            return self.send(200, row["receipt"]) if row else self.send(404, {})
        if self.path != "/api":
            return self.send(404, {})
        try:
            with connect() as db:
                rows = campaigns(db)
                work = db.execute("""SELECT operation,campaign,state,spec->>'framework' AS release,
                                 evidence,updated,created,job_uid,
                                 (SELECT jsonb_object_agg(t.role,t.state)
                                  FROM arc_turn t WHERE t.operation=w.operation) AS agents
                                 FROM arc_work w ORDER BY updated DESC LIMIT 50""").fetchall()
                audit = db.execute("""SELECT campaign,action,reason,created FROM arc_audit
                                 ORDER BY id DESC LIMIT 20""").fetchall()
            self.send(
                200,
                dict(
                    campaigns=rows,
                    work=work,
                    audit=audit,
                    framework=self.server.release,
                    fixtures=self.server.fixtures,
                    subscription="blocked",
                    sandbox=bool(os.getenv("ARC_SANDBOX_IMAGE")),
                ),
            )
        except psycopg.Error:
            self.send(503, {"error": "state unavailable"})

    def do_POST(self):
        if (
            not self.allowed()
            or self.path != "/api"
            or self.headers.get("Origin") != self.server.origin
            or self.headers.get("Content-Type") != "application/json"
            or self.headers.get("X-ARC-Control") != "1"
        ):
            return self.send(403, {})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8192:
                return self.send(413, {})
            data = json.loads(self.rfile.read(size))
            with connect() as db:
                result = change(db, data, self.client_address[0], self.server.fixtures)
            self.send(200, result)
        except (
            KeyError,
            TypeError,
            AttributeError,
            ValueError,
            psycopg.IntegrityError,
        ) as e:
            self.send(
                409,
                {
                    "error": str(e)
                    if type(e) is ValueError
                    else "invalid or duplicate request"
                },
            )
        except psycopg.Error:
            self.send(503, {"error": "state unavailable"})


def serve():
    done = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: done.set())
    signal.signal(signal.SIGINT, lambda *_: done.set())
    fixtures = os.getenv("ARC_FIXTURES") == "1"
    release = os.environ["ARC_RELEASE"]
    with connect() as db:
        migrate(db)
        from .jobs import Kubernetes

        leader = Coordinator(db, release, Kubernetes() if fixtures else None)
        with ThreadingHTTPServer(("0.0.0.0", 8080), Handler) as server:
            server.origin = os.environ["ARC_ORIGIN"]
            server.release = release
            server.fixtures = fixtures
            server.tick = 0
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                while not done.is_set():
                    if fixtures:
                        leader.tick()
                    else:
                        db.execute("SELECT 1")
                    server.tick = time.monotonic()
                    done.wait(2)
            finally:
                server.shutdown()
