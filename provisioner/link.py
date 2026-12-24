"""Loopback companion to the trusted ARC router. Never stores user tokens."""
import base64
import hashlib
import html
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from urllib.parse import parse_qs, urlencode, urlsplit

from .github import personal_repository
from .planner import Binding

ROOT = "/_arc/github"
ORIGIN = os.getenv("ARC_ORIGIN", "")
CALLBACK = ORIGIN + ROOT + "/callback"


def api(path, token=None, data=None, host="api.github.com", method=None):
    headers = {"User-Agent": "ARC-link", "Accept": "application/json",
               "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    conn = http.client.HTTPSConnection(host, timeout=8)
    try:
        conn.request(method or ("POST" if data else "GET"), path,
                     json.dumps(data) if data else None, headers)
        r = conn.getresponse()
        if r.status == 204:
            return None
        if r.status not in (200, 201):
            raise ValueError("GitHub unavailable")
        raw = r.read(4194305)
        if len(raw) > 4194304:
            raise ValueError("response too large")
        return json.loads(raw)
    finally:
        conn.close()


def setup(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS pending(
        state TEXT PRIMARY KEY, uid TEXT, session TEXT, verifier TEXT, expires INTEGER);
    CREATE TABLE IF NOT EXISTS links(
        uid TEXT PRIMARY KEY, github INTEGER UNIQUE, login TEXT, observed INTEGER);
    CREATE TABLE IF NOT EXISTS projects(
        uid TEXT, installation INTEGER, repository INTEGER UNIQUE, full_name TEXT);
    """)


def begin(db, cfg, uid, session):
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    now = int(time.time())
    with db:
        db.execute("DELETE FROM pending WHERE expires <= ? OR session=?", (now, session))
        db.execute("INSERT INTO pending VALUES(?,?,?,?,?)",
                   (state, uid, session, verifier, now + 300))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    return "https://github.com/login/oauth/authorize?" + urlencode(dict(
        client_id=cfg["client_id"], redirect_uri=CALLBACK, state=state,
        code_challenge=challenge.decode().rstrip("="), code_challenge_method="S256",
        prompt="select_account", allow_signup="false"))


def collect(cfg, uid, token, request):
    user = request("/user", token)
    github = user["id"]
    if (type(github) is not int or github <= 0 or user["type"] != "User"
            or not re.fullmatch("[A-Za-z0-9-]{1,100}", user["login"])):
        raise ValueError("invalid GitHub identity")
    binding = Binding(uid, "", github=github, active=True)
    installs = request("/user/installations?per_page=100", token)
    projects = []
    if installs["total_count"] != len(installs["installations"]):
        raise ValueError("incomplete installation list")
    for item in installs["installations"]:
        if item["account"]["id"] != github or item["app_id"] != cfg["id"]:
            continue
        if item["repository_selection"] != "selected" or item["suspended_at"] is not None:
            continue
        iid = item["id"]
        if type(iid) is not int or iid <= 0:
            raise ValueError("invalid installation")
        for page in range(1, 11):
            batch = request(f"/user/installations/{iid}/repositories?per_page=50&page={page}", token)
            for repo in batch["repositories"]:
                if repo["archived"] or repo["disabled"]:
                    continue
                target = personal_repository(binding, item, repo, cfg["id"])
                projects.append((uid, iid, target.repository, target.full_name))
            if len(projects) == batch["total_count"]:
                break
        else:
            raise ValueError("incomplete repository list")
    return github, user["login"], projects


def finish(db, cfg, uid, session, query, request=api):
    q = parse_qs(query, strict_parsing=True, keep_blank_values=True, max_num_fields=8)
    if any(len(q.get(k, [])) != 1 or not q[k][0] for k in ("state", "code")) or "error" in q:
        raise ValueError("invalid callback")
    with db:
        row = db.execute("""DELETE FROM pending WHERE state=? AND uid=? AND session=?
                         AND expires>? RETURNING verifier""",
                         (q["state"][0], uid, session, int(time.time()))).fetchone()
    if not row:
        raise ValueError("expired callback")
    data = dict(client_id=cfg["client_id"], client_secret=cfg["client_secret"],
                code=q["code"][0], code_verifier=row[0], redirect_uri=CALLBACK)
    token = request("/login/oauth/access_token", data=data, host="github.com")["access_token"]
    try:
        github, login, projects = collect(cfg, uid, token, request)
    finally:
        basic = base64.b64encode((cfg["client_id"] + ":" + cfg["client_secret"]).encode())
        revoke(cfg["client_id"], basic.decode(), token)
    with db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT github FROM links WHERE uid=?", (uid,)).fetchone()
        if old and old[0] != github:
            raise ValueError("identity changed")
        db.execute("""INSERT INTO links VALUES(?,?,?,?) ON CONFLICT(uid) DO UPDATE SET
                   login=excluded.login,observed=excluded.observed""",
                   (uid, github, login, int(time.time())))
        db.execute("DELETE FROM projects WHERE uid=?", (uid,))
        db.executemany("INSERT INTO projects VALUES(?,?,?,?)", projects)


def revoke(client, basic, token):
    conn = http.client.HTTPSConnection("api.github.com", timeout=8)
    try:
        conn.request("DELETE", "/applications/" + client + "/token",
                     json.dumps({"access_token":token}),
                     {"Authorization":"Basic " + basic, "Content-Type":"application/json",
                      "User-Agent":"ARC-link"})
        if conn.getresponse().status != 204:
            raise ValueError("revoke failed")
    finally:
        conn.close()


def status(db, uid):
    row = db.execute("SELECT login,observed FROM links WHERE uid=?", (uid,)).fetchone()
    projects = db.execute("SELECT full_name FROM projects WHERE uid=? ORDER BY full_name", (uid,))
    return dict(login=row[0] if row else None, observed=row[1] if row else None,
                projects=[r[0] for r in projects])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body, kind="text/html; charset=utf-8", location=None):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        db = sqlite3.connect("/state/links.db")
        try:
            uid, session = self.headers["X-ARC-Subject"], self.headers["X-ARC-Session"]
            if not uid or not session:
                raise ValueError()
            path = urlsplit(self.path)
            cfg = self.server.cfg
            if path.path == ROOT + "/callback":
                finish(db, cfg, uid, session, path.query)
                return self.reply(303, "", location=ROOT)
            if path.path == ROOT + "/connect":
                return self.reply(303, "", location=begin(db, cfg, uid, session))
            info = status(db, uid)
            if path.path == ROOT + "/status":
                return self.reply(200, json.dumps(info), "application/json")
            login = html.escape(info["login"] or "No account linked")
            repos = "".join("<li>" + html.escape(s) + "</li>" for s in info["projects"])
            app = "https://github.com/apps/" + cfg["slug"] + "/installations/new"
            self.reply(200, f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>GitHub · ARC</title><main><h1>GitHub · ARC</h1><p>{login}</p>
<p><a href="{ROOT}/connect">Verify account and refresh repositories</a></p>
<p><a href="{app}" target="_blank" rel="noopener noreferrer">Choose personal repositories on GitHub</a>
 · <a href="https://github.com/new" target="_blank" rel="noopener noreferrer">Create a repository</a></p>
<p>Choose Only select repositories. Return here and verify again after changing access.</p>
<h2>Last verified personal repositories</h2><ul>{repos}</ul>
<p>Campaigns require a reviewed project and an enrolled Git connection. Linking alone does not start work.</p>
<a href="/">Return to ARC</a></main>""")
        except Exception as exc:
            print("GitHub link failed", type(exc).__name__, flush=True)
            self.reply(409, 'Could not verify this account. <a href="/_arc/github">Retry with the same GitHub account</a>')
        finally:
            db.close()


def main():
    os.umask(0o077)
    cfg = json.loads(Path("/oauth/client.json").read_text())
    if not ORIGIN.startswith("https://") or not re.fullmatch("[a-z0-9-]+", cfg["slug"]):
        raise ValueError()
    db = sqlite3.connect("/state/links.db")
    setup(db)
    db.close()
    server = ThreadingHTTPServer(("127.0.0.1", 8181), Handler)
    server.cfg = cfg
    server.serve_forever()


if __name__ == "__main__":
    main()
