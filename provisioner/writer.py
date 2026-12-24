"""Constrained execution for the approved base release. Never accepts manifests."""
import base64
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
            return data
        namespaces = ["arc-"+row.stack+"-"+s for s in ("controller","inference","evaluation")]
        objects = list(bundle(namespaces,pairing=True))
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
            params.append(dict(stack=row.stack, mode="running" if row.active else "suspended"))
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
                       GitHub=identities[r["Subject"]])
                  for r in routes if r["Subject"] in profiles and r["Subject"] in identities]
        selection = json.dumps(dict(Issued=now, Routes=source)).encode()
        self.api("PATCH","/api/v1/namespaces/arc-router/secrets/arc-personal-routes",
                 {"data":{"routes.json":base64.b64encode(projection).decode(),
                          "source.json":base64.b64encode(selection).decode()}})
        return {"requested":len(params),"ready":len(routes)}
