"""Internal operator interface. Expose only behind a verified private network boundary."""

import ipaddress
import json
import os
import hmac
import re
import signal
import ssl
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import psycopg

from . import capacity, catalog, connections, graph, live, pairing, recovery, topology
from .control import Coordinator, campaigns, change
from .repository import open_repository
from .storage import connect, digest, encode, migrate

# Serialize temporary Git fetches independently of polling and the scheduler.
_review_slot = threading.Lock()


def package_review(db, data):
    if (
        not isinstance(data, dict)
        or set(data) != {"name"}
        or not isinstance(data["name"], str)
    ):
        raise ValueError("invalid campaign")
    row = db.execute(
        "SELECT name,repository,package,github_project FROM arc_campaign WHERE name=%s AND mode='subscription'",
        (data["name"],),
    ).fetchone()
    project = row.get("github_project") if row else None
    if not row or not (live.app_id(row["name"], row["repository"], project)
                       if project else live.registration(row["name"], row["repository"])):
        raise ValueError("repository not registered")
    if not _review_slot.acquire(blocking=False):
        raise ValueError("Another package check is running. Retry shortly.")
    try:
        with open_repository(row["name"], row["repository"], *([project] if project else [])) as repo:
            if project and not row["package"]:
                main = repo.heads().get("refs/heads/main", "")
                return dict(package="", main=main, relation="unbound", paths=[], total=0, different=0)
            return repo.package_review(row["package"])
    except (OSError, KeyError, ValueError, subprocess.SubprocessError):
        raise ValueError(
            "Could not verify package history. Check repository access and revisions."
        ) from None
    finally:
        _review_slot.release()


PERSONAL_UI = Path("/var/run/arc-dashboard")


def personal_dashboard():
    """Use one atomic projected volume generation for the assigned stack only."""
    stack = os.getenv("ARC_GIT_STACK", "")
    if os.getenv("ARC_ROUTED") != "1" or not re.fullmatch(r"u[a-f0-9]{19}", stack):
        return None
    try:
        root = (PERSONAL_UI / "..data").resolve(strict=True)
        if (
            root.parent == PERSONAL_UI
            and re.fullmatch("[0-9a-f]{40}", os.getenv("ARC_RELEASE", ""))
            and (root / "stack").read_text() == stack
            and (root / "base").read_text() == os.environ["ARC_RELEASE"]
            and re.fullmatch("[0-9a-f]{40}", (root / "revision").read_text())
            and (root / "index.html").is_file()
        ):
            return root
    except (OSError, KeyError, UnicodeError):
        pass
    return None


PACKAGED = Path(__file__).with_name("dist")
LOCAL = Path(__file__).resolve().parents[2] / "frontend" / "dist"
TYPES = {
    ".html": "text/html",
    ".txt": "text/plain",
    ".css": "text/css",
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".webp": "image/webp",
    ".wasm": "application/wasm",
}


class PrivateHTTPS(ThreadingHTTPServer):
    """Direct tailnet listener. Authorize the TCP peer before parsing any request."""

    network = ipaddress.ip_network("100.64.0.0/10")

    def reload_certificate(self):
        cert = Path("/tls/tls.crt")
        version = cert.stat().st_ino
        if getattr(self, "cert_version", None) != version:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(cert, "/tls/tls.key")
            self.context = context
            self.cert_version = version

    def verify_request(self, request, address):
        return ipaddress.ip_address(address[0]) in self.network

    def process_request_thread(self, request, client_address):
        request.settimeout(10)
        try:
            tls = self.context.wrap_socket(request, server_side=True)
        except (OSError, ssl.SSLError):
            request.close()
            return
        super().process_request_thread(tls, client_address)


def history(db, query):
    """Stable cursors use immutable trial creation order and audit sequence."""
    args = parse_qs(query, keep_blank_values=True, max_num_fields=3)
    if not args.keys() <= {"work", "audit", "history"} or any(
        len(v) != 1 for v in args.values()
    ):
        raise ValueError("unexpected history parameters")
    campaign = args.get("history", [None])[0]
    if campaign is not None and not re.fullmatch("[a-z][a-z0-9-]{0,62}", campaign):
        raise ValueError("invalid history campaign")
    work_id = args.get("work", [None])[0]
    audit_id = args.get("audit", [None])[0]
    if work_id is not None and not re.fullmatch(
        "[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", work_id
    ):
        raise ValueError("invalid operation")
    if audit_id is not None and not re.fullmatch("[1-9][0-9]{0,18}", audit_id):
        raise ValueError("invalid audit sequence")
    work = db.execute(
        """SELECT operation,campaign,state,spec->>'framework' AS release,
                  evidence,updated,created,job_uid,
                  (SELECT jsonb_object_agg(t.role,t.state)
                   FROM arc_turn t WHERE t.operation=w.operation) AS agents
           FROM arc_work w WHERE (%s::text IS NULL OR campaign=%s) AND (%s::uuid IS NULL OR
               (created,operation)<(SELECT created,operation FROM arc_work WHERE operation=%s::uuid))
           ORDER BY created DESC,operation DESC LIMIT 51""",
        (campaign, campaign, work_id, work_id),
    ).fetchall()
    audit = db.execute(
        """SELECT id::text AS cursor,campaign,action,created,
                  changes->'before' AS prior,changes->'after' AS current
           FROM arc_audit WHERE (%s::text IS NULL OR campaign=%s) AND (%s::bigint IS NULL OR id<%s::bigint)
           ORDER BY id DESC LIMIT 21""",
        (campaign, campaign, audit_id, audit_id),
    ).fetchall()
    older = dict(
        work=str(work[49]["operation"]) if len(work) > 50 else None,
        audit=audit[19]["cursor"] if len(audit) > 20 else None,
    )
    return work[:50], audit[:20], older


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(
        self, code, payload, mime="application/json", *, cache="no-store", etag=None
    ):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, default=str).encode()
        if etag:
            tags = self.headers.get("If-None-Match", "").split(",")
            if any(tag.strip().removeprefix("W/") in ("*", etag) for tag in tags):
                code = 304
        self.send_response(code)
        if etag:
            self.send_header("ETag", etag)
        if code != 304:
            if mime.startswith("text/") or mime == "application/json":
                mime += "; charset=utf-8"
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", cache)
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' blob:; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if code != 304 and self.command != "HEAD":
            self.wfile.write(payload)

    def allowed(self):
        if os.getenv("ARC_ROUTED") == "1":
            secret = os.getenv("ARC_UPSTREAM", "")
            supplied = self.headers.get_all("X-ARC-Upstream") or []
            if (
                len(secret) < 32
                or len(supplied) != 1
                or not hmac.compare_digest(supplied[0].encode(), secret.encode())
            ):
                return False
        if getattr(self.server, "health_only", False):
            return False
        host = self.headers.get_all("Host") or []
        return len(host) == 1 and host[0] in (
            self.server.origin.split("://", 1)[1],
            *getattr(self.server, "aliases", ()),
        )

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = self.path.partition("?")[0]
        if path in ("/ready", "/health"):
            ready = time.monotonic() - self.server.tick < 30
            return self.send(200 if ready else 503, {"ready": ready})
        if not self.allowed():
            return self.send(403, {})
        if path == "/codex/status" and getattr(self.server, "pairing", None):
            return self.send(*self.server.pairing.call(path, {}))
        if path=="/codex/arc-login.py" and getattr(self.server,"pairing",None):
            return self.send(200,Path(__file__).with_name("browser_helper.py").read_bytes(),"application/octet-stream")
        if path == "/favicon.ico":
            return self.send(204, b"")
        if path in ("/", "/index.html") or path.startswith("/assets/"):
            return self.dashboard(path)
        if path == "/topology":
            return self.topology()
        if path == "/research":
            try:
                args = {
                    k: v[0]
                    for k, v in parse_qs(
                        self.path.partition("?")[2], max_num_fields=8
                    ).items()
                }
                with connect() as db:
                    if args.get("tool", "").startswith("data."):
                        from . import products

                        data = products.dashboard(db, args)
                    elif "tool" in args:
                        from . import knowledge

                        data = knowledge.dashboard(db, args)
                    elif "artifact" in args:
                        data = graph.public_artifact(
                            db, args["campaign"], args["artifact"]
                        )
                    else:
                        data = graph.view(
                            db,
                            args["campaign"],
                            args.get("q", ""),
                            args.get("node"),
                            args.get("before"),
                            frontier_offset=args.get("frontier_offset", 0),
                            activity=args.get("activity") == "1",
                        )
                return self.send(200, encode(data) if "artifact" in args else data)
            except (ValueError, KeyError, TypeError, psycopg.DataError):
                return self.send(400, {"error": "invalid research query"})
            except psycopg.Error:
                return self.send(503, {"error": "state unavailable"})
        match = re.fullmatch("/receipts/([a-f0-9]{64})", path)
        if match:
            with connect() as db:
                row = db.execute(
                    """SELECT a.data FROM arc_artifact a
                    JOIN arc_work w ON w.evidence=a.digest
                    WHERE w.state='finished' AND w.evidence=%s""",
                    (match[1],),
                ).fetchone()
            return (
                self.send(200, bytes(row["data"]))
                if row and digest(bytes(row["data"])) == match[1]
                else self.send(404, {})
            )
        if path != "/api":
            return self.send(404, {})
        try:
            with connect() as db:
                rows = campaigns(db)
                fleet = capacity.fleet(db)
                fleet["controller_ready"] = time.monotonic() - self.server.tick < 30
                profile = capacity.profile(db)
                if not self.server.fixtures:
                    profile["recovery"] = recovery.view(db, profile)
                gpu = capacity.gpu(db)
                work, audit, older = history(db, self.path.partition("?")[2])
            self.send(
                200,
                dict(
                    campaigns=rows,
                    repositories=connections.available(rows, live.registration),
                    githubApp=connections.github_app(),
                    fleet=fleet,
                    profile=profile,
                    gpu=gpu,
                    work=work,
                    audit=audit,
                    older=older,
                    framework=self.server.release,
                    fixtures=self.server.fixtures,
                    subscription=(
                        "configured"
                        if os.getenv("ARC_SUBSCRIPTION_IMAGE")
                        else "blocked"
                    ),
                    sandbox=bool(os.getenv("ARC_SANDBOX_IMAGE")),
                ),
            )
        except (ValueError, psycopg.DataError):
            self.send(400, {"error": "invalid history cursor"})
        except psycopg.Error:
            self.send(503, {"error": "state unavailable"})

    def dashboard(self, path):
        # Only the isolated workspace host may serve user-authored scripts.
        origin = os.getenv("ARC_ORIGIN", "")
        stack = os.getenv("ARC_GIT_STACK", "")
        custom = None
        if origin.startswith(
            f"https://{stack}."
        ) and origin == "https://" + self.headers.get("Host", ""):
            custom = personal_dashboard()
        root = custom or (PACKAGED if PACKAGED.is_dir() else LOCAL)
        cache = "private, no-cache"
        if path in ("/", "/index.html"):
            file = root / "index.html"
        else:
            if not re.fullmatch(r"/assets/[A-Za-z0-9_][A-Za-z0-9_.-]*", path):
                return self.send(404, {})
            file = root / (path[8:] if custom else path[1:])
            if file.suffix not in TYPES or file.suffix == ".html":
                return self.send(404, {})
            if not custom and re.search(r"-[A-Za-z0-9_-]{8,}$", file.stem):
                cache = "private, max-age=31536000, immutable"
        try:
            if not file.resolve().is_relative_to(root.resolve()) or not file.is_file():
                return self.send(404, {})
            payload = file.read_bytes()
            if file.suffix == ".html" and os.getenv("ARC_ROUTED") == "1":
                payload = payload.replace(b"<html ", b"<html data-routed ", 1)
        except OSError:
            return self.send(404, {})
        return self.send(
            200, payload, TYPES[file.suffix], cache=cache, etag=f'"{digest(payload)}"'
        )

    def topology(self):
        try:
            args = parse_qs(
                self.path.partition("?")[2], keep_blank_values=True, max_num_fields=1
            )
            campaign = args["campaign"][0]
            if not campaign.strip() or len(campaign) > 255 or "\x00" in campaign:
                raise ValueError
            with connect() as db:
                data = topology.snapshot(db, campaign)
        except (KeyError, ValueError, psycopg.DataError):
            return self.send(400, {"error": "invalid topology query"})
        except psycopg.Error:
            return self.send(503, {"error": "state unavailable"})
        if data is None:
            return self.send(404, {"error": "unknown campaign"})
        payload = encode(data)
        return self.send(
            200, payload, cache="private, no-cache", etag=f'"{digest(payload)}"'
        )

    def do_POST(self):
        if (
            not self.allowed()
            or self.path
            not in (
                "/api",
                "/research",
                "/refresh",
                "/models",
                "/package-review",
                "/agent-secrets",
                *pairing.ACTIONS,
            )
            or self.headers.get_all("Origin")
            != [self.server.origin.split("://")[0] + "://" + self.headers["Host"]]
            or self.headers.get("Content-Type") != "application/json"
            or self.headers.get("X-ARC-Control") != "1"
        ):
            return self.send(403, {})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            large = self.path in ("/api", "/research", "/agent-secrets")
            upload = self.path == "/api" and self.headers.get("X-ARC-Attachments") == "1"
            if not 0 < size <= (28 << 20 if upload else 262144 if large else 8192):
                return self.send(413, {})
            data = json.loads(self.rfile.read(size))
            chat_request = self.path == "/api" and isinstance(data, dict) and data.get("action") == "chat"
            if self.path == "/api" and size > 8192 and not (chat_request and data.get("verb") == "send"):
                return self.send(413, {})
            if upload and size > 262144:
                files = data.get("attachments")
                if not isinstance(files, list) or len(files) > 10 or size - sum(
                    len(f["data"]) for f in files if isinstance(f,dict) and isinstance(f.get("data"),str)
                ) > 262144:
                    return self.send(413, {})
            if self.path == "/agent-secrets":
                from . import agent_env

                if self.server.fixtures or not agent_env.enabled():
                    return self.send(404, {})
                try:
                    with connect() as db:
                        result = agent_env.command(db, data)
                except psycopg.errors.UniqueViolation:
                    return self.send(409, {"error": "That variable already exists."})
                except Exception as exc:
                    # No parser, driver or encryption diagnostics cross this boundary.
                    message = str(exc) if type(exc) is ValueError and str(exc) in agent_env.MESSAGES else "Secret request failed."
                    return self.send(409, {"error": message})
                return self.send(200, result)
            if self.path in pairing.ACTIONS:
                if not getattr(self.server, "pairing", None):
                    return self.send(404, {})
                return self.send(*self.server.pairing.call(self.path, data))
            with connect() as db:
                if chat_request:
                    from . import chat
                    service=getattr(self.server,"chat",None)
                    if not service:
                        return self.send(503,{"error":"Chat is unavailable in this workspace."})
                    verified=self.headers.get("X-ARC-Verified-Project")
                    if verified and (os.getenv("ARC_PAIRING_REQUIRED")!="1" or data.get("campaign")):
                        raise ValueError("Unexpected repository selection.")
                    result=chat.command(db,data,json.loads(verified) if verified else None)
                    if data["verb"]=="send":
                        service.wake.set()
                elif self.path == "/package-review":
                    if self.server.fixtures:
                        return self.send(403, {})
                    result = package_review(db, data)
                elif self.path == "/models":
                    if self.server.fixtures or data != {}:
                        return self.send(403, {})
                    result = catalog.request(db)
                elif self.path == "/refresh":
                    if self.server.fixtures or not isinstance(data, dict):
                        return self.send(403, {})
                    result = recovery.request(db, data, self.client_address[0])
                elif self.path == "/research":
                    if isinstance(data,dict) and data.get("tool") == "data.read":
                        from . import products

                        campaign = data.pop("campaign")
                        data.pop("tool")
                        result = products.read(db, campaign, "data.read", data)
                    else:
                        result = graph.command(db, data, self.client_address[0])
                else:
                    project = None
                    if self.headers.get("X-ARC-Verified-Project"):
                        if (os.getenv("ARC_ROUTED") != "1" or os.getenv("ARC_PAIRING_REQUIRED") != "1"
                                or data.get("action") not in ("create","preview-knowledge","create-with-knowledge")):
                            raise ValueError("personal campaign required")
                        project = json.loads(self.headers["X-ARC-Verified-Project"])
                    discovery = data.get("action") in ("preview-knowledge", "create-with-knowledge")
                    if discovery and not _review_slot.acquire(blocking=False):
                        raise ValueError("Another repository review is running. Retry shortly.")
                    try:
                        result = change(
                            db, data, self.client_address[0], self.server.fixtures, project=project
                        )
                    finally:
                        if discovery:
                            _review_slot.release()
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
                    "error": (
                        str(e)
                        if type(e) is ValueError
                        else "invalid or duplicate request"
                    )
                },
            )
        except psycopg.Error:
            self.send(503, {"error": "state unavailable"})


def initial_connection(done):
    """Allow the database route to become ready before acquiring leadership."""
    for delay in (1, 2, 4, 8):
        try:
            return connect()
        except psycopg.OperationalError:
            if done.wait(delay):
                return None
    return connect()


def validate_runtime():
    """Validate deployment dependencies before serving or scheduling work."""
    if not re.fullmatch(live.IMAGE.format("evaluator"), os.getenv("ARC_CHECKS_IMAGE", "")):
        raise ValueError("ARC_CHECKS_IMAGE must pin the checks evaluator")
    for role in ("subscription", "transfer"):
        key = "ARC_" + role.upper() + "_IMAGE"
        if not re.fullmatch(live.IMAGE.format(role), os.getenv(key, "")):
            raise ValueError(f"{key} must pin the {role} image")
    if not os.getenv("ARC_GIT_CA") or not os.getenv("ARC_GIT_STACK"):
        raise ValueError("GitHub App trust and repository scope required")
    if os.getenv("ARC_PAIRING_REQUIRED") == "1" and os.getenv("ARC_DEVICE_LOGIN") != "1":
        raise ValueError("a pairing driver is required to verify the subscription")


def serve():
    done = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: done.set())
    signal.signal(signal.SIGINT, lambda *_: done.set())
    fixtures = os.getenv("ARC_FIXTURES") == "1"
    release = os.environ["ARC_RELEASE"]
    connection = initial_connection(done)
    if connection is None:
        return
    with connection as db:
        migrate(db)
        from .jobs import Kubernetes
        from . import incidents

        pairing_required = os.getenv("ARC_PAIRING_REQUIRED") == "1"
        image = os.getenv("ARC_SUBSCRIPTION_IMAGE")
        if not fixtures:
            validate_runtime()
        leader = Coordinator(db, release, Kubernetes())
        with ThreadingHTTPServer(("0.0.0.0", 8080), Handler) as server:
            server.pairing = pairing.configured(image) if pairing_required else None
            from . import chat_runtime

            if not fixtures:
                from . import knowledge_import, product_jobs

                threading.Thread(target=product_jobs.worker, args=(done,), daemon=True).start()

                threading.Thread(
                    target=knowledge_import.worker, args=(done,), daemon=True
                ).start()
            server.chat = chat_runtime.start(image) if not fixtures else None
            server.origin = os.environ["ARC_ORIGIN"]
            server.release = release
            server.fixtures = fixtures
            server.tick = 0
            from .mcp import api

            tools = api.start() if os.getenv("ARC_MCP_HOST") else None
            private = None
            if (
                os.environ.get("ARC_TAILNET_TLS") == "1"
                and os.getenv("ARC_ROUTED") != "1"
            ):
                server.health_only = True
                private = PrivateHTTPS(("0.0.0.0", 8444), Handler)
                private.reload_certificate()
                private.origin = "https://arc.lab:4443"
                private.aliases = ("arc-staging.lab:4443",) if fixtures else ()
                private.release, private.fixtures = release, fixtures
                private.tick = 0
                threading.Thread(target=private.serve_forever, daemon=True).start()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                while not done.is_set():
                    if server.pairing:
                        server.pairing.tick()
                        expected = server.pairing.snapshot()
                        incidents.watch(leader, expected[0], subject=expected[1])
                        if not server.pairing.dispatch(leader.tick,expected):
                            incidents.drain_effects(leader)
                            db.execute("SELECT 1")
                    else:
                        if not fixtures:
                            incidents.watch(leader, "connected")
                        leader.tick()
                    server.tick = time.monotonic()
                    if private:
                        try:
                            private.reload_certificate()
                        except OSError:
                            # Secret projection may be mid-rotation. Keep the last valid pair.
                            pass
                        private.tick = server.tick
                    done.wait(2)
            finally:
                if server.chat:
                    server.chat.close()
                if server.pairing:
                    server.pairing.close()
                if tools:
                    tools.shutdown()
                    tools.server_close()
                server.shutdown()
                if private:
                    private.shutdown()
                    private.server_close()
