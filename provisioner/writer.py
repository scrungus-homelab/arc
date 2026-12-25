"""Constrained execution for the approved base release. Never accepts manifests."""
import base64
import datetime as dt
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import threading
import time

from cryptography.fernet import Fernet
from .certificates import bundle

KEYS = Path("/writer")
SERVICE = Path("/var/run/secrets/kubernetes.io/serviceaccount")
STACK = re.compile(r"u[a-f0-9]{19}")


def request(method, path, payload=None):
    ctx = ssl.create_default_context(cafile=SERVICE/"ca.crt")
    conn = http.client.HTTPSConnection("kubernetes.default.svc",443,context=ctx,timeout=4)
    try:
        headers = {"Authorization":"Bearer " + (SERVICE/"token").read_text().strip(),
                   "Content-Type":"application/merge-patch+json" if method=="PATCH" else "application/json"}
        conn.request(method, path, json.dumps(payload) if payload else None, headers)
        response = conn.getresponse()
        raw = response.read(1048576)
        if method=="GET" and response.status==404:
            return None
        if response.status not in (200,201):
            raise RuntimeError(f"API status {response.status}")
        return json.loads(raw)
    finally:
        conn.close()


def renew(data, now):
    """Persist the entire new generation before asking Argo to switch mounts."""
    expires = min(dt.datetime.fromisoformat(o["metadata"]["annotations"]["arc.io/expires"])
                  for o in data["objects"] if o["type"] == "kubernetes.io/tls")
    if expires > now + dt.timedelta(days=45):
        if any(o["metadata"]["name"].startswith("arc-tools-tls") for o in data["objects"]):
            return False
        # Older stacks predate the turn API. Preserve their existing trust.
        ns = "arc-"+data["stack"]+"-controller"
        tools = list(bundle([ns], tools=True))[-1]
        tools["immutable"] = True
        tools["metadata"]["name"] += data.get("suffix", "")
        data["objects"].append(tools)
        return True
    suffix = "-" + secrets.token_hex(8)
    namespaces = ["arc-"+data["stack"]+"-"+s for s in ("controller","inference","evaluation")]
    fresh = list(bundle(namespaces, pairing=True, tools=True))
    for obj in fresh:
        obj["metadata"]["name"] += suffix
        obj["immutable"] = True
    data["objects"] = fresh + [o for o in data["objects"] if o["type"] == "Opaque"]
    data["suffix"] = suffix
    return True


def environment_key(namespace):
    return dict(apiVersion="v1", kind="Secret", type="Opaque", immutable=True,
                metadata=dict(name="arc-env-v1", namespace=namespace),
                data={field:base64.b64encode(secrets.token_hex(32).encode()).decode() for field in ("secret","egress")})


def material(db, cipher, row):
    if not row.active or not STACK.fullmatch(row.stack):
        raise ValueError("inactive or invalid identity")
    key = [row.stack]
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS envelopes(stack TEXT PRIMARY KEY, sealed BLOB NOT NULL)")
        previous = db.execute("SELECT sealed FROM envelopes WHERE stack=?",key).fetchone()
        if previous:
            data = json.loads(cipher.decrypt(previous[0]))
            if (data["uid"],data["stack"]) != (row.uid,row.stack):
                raise ValueError("reservation mismatch")
            updated = renew(data, dt.datetime.now(dt.timezone.utc))
            if not any(o["metadata"]["name"] == "arc-env-v1" for o in data["objects"]):
                data["objects"].append(environment_key("arc-"+row.stack+"-controller"))
                updated = True
            if updated:
                db.execute("UPDATE envelopes SET sealed=? WHERE stack=?",
                           (cipher.encrypt(json.dumps(data).encode()), row.stack))
            return data
        namespaces = ["arc-"+row.stack+"-"+s for s in ("controller","inference","evaluation")]
        objects = list(bundle(namespaces,pairing=True,tools=True))
        objects.append(environment_key(namespaces[0]))
        secret = secrets.token_urlsafe(48)
        objects.append(dict(apiVersion="v1",kind="Secret",type="Opaque",
                            metadata=dict(name="arc-upstream",namespace=namespaces[0]),
                            data=dict(secret=base64.b64encode(secret.encode()).decode())))
        for obj in objects:
            obj["immutable"] = True
        data = dict(uid=row.uid, stack=row.stack, objects=objects, upstream=secret)
        db.execute("INSERT INTO envelopes VALUES(?,?)",(row.stack,cipher.encrypt(json.dumps(data).encode())))
        return data


def bootstrap(data, api=request):
    for obj in data["objects"]:
        ns = obj["metadata"]["namespace"]
        name = obj["metadata"]["name"]
        path = "/api/v1/namespaces/"+ns+"/secrets"
        found = api("GET",path+"/"+name)
        if found is None:
            found = api("POST",path,obj)
        if found["data"] != obj["data"] or found.get("immutable") is not True:
            raise ValueError("credential ownership mismatch")
    ns = "arc-"+data["stack"]+"-controller"
    deployment = api("GET","/apis/apps/v1/namespaces/"+ns+"/deployments/arc-controller")
    if not deployment:
        return False
    if data.get("suffix"):
        volumes = deployment["spec"]["template"]["spec"]["volumes"]
        if not any(v.get("secret", {}).get("secretName") == "arc-scheduler-tls"+data["suffix"] for v in volumes):
            return False
    status = deployment.get("status",{})
    return (status.get("observedGeneration")==deployment["metadata"]["generation"] and
            status.get("updatedReplicas")==status.get("readyReplicas")==1)


class Generator(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        try:
            size = int(self.headers["Content-Length"])
            if self.path!="/api/v1/getparams.execute" or not 0<size<=8192 or not hmac.compare_digest(
                self.headers.get("Authorization",""), "Bearer "+self.server.token
            ):
                raise ValueError()
            if json.loads(self.rfile.read(size))["applicationSetName"]!="arc-personal":
                raise ValueError()
            params = self.server.writer.parameters()
            payload = json.dumps({"output":{"parameters":params}}).encode()
        except Exception:
            self.send_error(503)
            return
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def setup(self):
        self.request.settimeout(5)
        super().setup()


class Writer:
    def __init__(self, cipher, api=request):
        self.api = api
        self.cipher = cipher
        self.snapshot = (0,[])

    @classmethod
    def start(cls):
        self = cls(Fernet((KEYS/"key").read_bytes().strip()))
        server = HTTPServer(("",8081),Generator)
        server.writer = self
        server.token = (KEYS/"token").read_text().strip()
        if len(server.token)<40:
            raise ValueError("short plugin token")
        threading.Thread(target=server.serve_forever,daemon=True).start()
        return self

    def parameters(self):
        until, params = self.snapshot
        if time.monotonic() >= until:
            raise ValueError("stale inventory")
        return params

    def sync(self, db, result, profiles=frozenset()):
        # Retain suspended deployments. Never materialize an observation-only tombstone.
        now = int(time.time())
        params, active, routes = [], [], []
        db.execute("CREATE TABLE IF NOT EXISTS envelopes(stack TEXT PRIMARY KEY, sealed BLOB NOT NULL)")
        known = {x[0] for x in db.execute("SELECT stack FROM envelopes")}
        for row in result.bindings:
            if not STACK.fullmatch(row.stack):
                raise ValueError("invalid stack")
            if row.active:
                active.append(material(db,self.cipher,row))
            elif row.stack not in known:
                continue
            if row.active:
                suffix = active[-1].get("suffix","")
            else:
                sealed, = db.execute("SELECT sealed FROM envelopes WHERE stack=?", (row.stack,)).fetchone()
                suffix = json.loads(self.cipher.decrypt(sealed)).get("suffix","")
            params.append(dict(stack=row.stack, tlsSuffix=suffix, mode="running" if row.active else "suspended"))
        self.snapshot = (time.monotonic()+90,params)
        for data in active:
            try:
                if not bootstrap(data,self.api):
                    continue
            except (OSError,RuntimeError,ValueError,KeyError) as exc:
                print("Waiting for stack",data["stack"],type(exc).__name__,flush=True)
                continue
            routes.append(dict(ID=data["stack"],Subject=data["uid"],Secret=data["upstream"],
                               Target="http://arc-controller.arc-"+data["stack"]+"-controller.svc:8080",Ready=True))
        if int(time.time())-now >= 75:
            raise TimeoutError()
        projection = json.dumps(dict(Issued=now,Routes=routes)).encode()
        identities = {r.uid: r.github for r in result.bindings if r.active and r.github}
        source = [dict(ID=r["ID"], Subject=r["Subject"], Ready=True, Source=True,
                       GitHub=identities[r["Subject"]],
                       GitRead=hmac.digest(r["Secret"].encode(), b"arc-git-read-v1", "sha256").hex())
                  for r in routes if r["Subject"] in profiles and r["Subject"] in identities]
        selection = json.dumps(dict(Issued=now, Routes=source)).encode()
        self.api("PATCH","/api/v1/namespaces/arc-router/secrets/arc-personal-routes",
                 {"data":{"routes.json":base64.b64encode(projection).decode(),
                          "source.json":base64.b64encode(selection).decode()}})
        return {"requested":len(params),"ready":len(routes)}
