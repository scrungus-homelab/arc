"""Controller side of a one-profile, single-flight device login."""

import ipaddress
import re
import os
import secrets
import socket
import ssl
import threading
import time
import uuid

from . import device, transfer
from .device import check, receive, send
from .jobs import SERVICE
from .live_jobs import Runtime, refresh_job
from .native import matches
from .storage import digest, encode

ACTIONS = ("/codex/browser", "/codex/callback", "/codex/probe", "/codex/connect", "/codex/progress", "/codex/cancel", "/codex/disconnect")


def login_job(image, mode="connect"):
    check(mode in device.MODES)
    operation = str(uuid.uuid4())
    job = refresh_job(image, operation)
    key = digest(encode(["login-v1", mode, operation, image]))
    job["metadata"]["name"] = "arc-login-" + operation
    job["metadata"]["annotations"]["arc.io/spec"] = key
    job["metadata"]["labels"] = {"arc.io/login": "v1"}
    job["spec"]["activeDeadlineSeconds"] = 300
    template = job["spec"]["template"]
    template["metadata"]["labels"]["arc.io/login"] = "v1"
    pod = template["spec"]
    # Keep CLI scratch data in bounded memory, separate from the profile.
    pod["volumes"][0]["emptyDir"]["medium"] = "Memory"
    c = pod["containers"][0]
    c["args"] = ["login-v1", mode, key]
    items = [
        dict(path=name, fieldRef=dict(apiVersion="v1", fieldPath=path))
        for name, path in device.FIELDS.items()
    ]
    pod["volumes"].append(
        dict(
            name="identity",
            projected=dict(
                defaultMode=0o440,
                sources=[
                    dict(secret=dict(name="arc-pairing-tls" + os.getenv("ARC_TLS_SUFFIX", ""))),
                    dict(downwardAPI=dict(items=items)),
                ],
            ),
        )
    )
    c["volumeMounts"].append(
        dict(name="identity", mountPath="/transfer-tls", readOnly=True)
    )
    return job


def exchange(channel, binding, cancel, publish):
    check(receive(channel) == binding and not cancel.is_set())
    send(channel, {"start": binding})
    if binding[1] in ("connect","browser"):
        data=receive(channel)
        if binding[1]=="browser":
            publish(device.browser_challenge(data["browser"]))
            until=time.monotonic()+235
            while not cancel.reply_ready.wait(0.25):
                check(not cancel.is_set() and time.monotonic()<until)
            check(not cancel.is_set())
            send(channel,device.callback(data["browser"],cancel.reply))
            cancel.reply=None
        else:
            publish(device.challenge(dict(type="chatgptDeviceCode",verificationUrl=data["url"],userCode=data["code"])))
        check(receive(channel) == {"verified": True} and not cancel.is_set())
        publish(None)
        send(channel, {"commit": binding[2]})
    result = receive(channel)
    check(type(result.get("connected")) is bool)
    if binding[1]=="probe" and result["connected"] and "subject" in result:
        check(isinstance(result["subject"],str) and re.fullmatch("[0-9a-f]{64}",result["subject"]))
        return result["subject"]
    return result["connected"]


def terminal(job):
    return any(
        c["type"] in ("Complete", "Failed") and c["status"] == "True"
        for c in job.get("status", {}).get("conditions", ())
    )


class Driver:
    """Only this deployment's inference namespace and profile are addressable."""

    def __init__(self, runtime):
        self.runtime = runtime

    def idle(self):
        # A mounted worker or refresh may still own the profile after restart.
        jobs = self.runtime.request()
        return all(terminal(job) for job in jobs["items"])

    def run(self, image, mode, cancel, publish):
        # On controller restart an orphan loses its socket. Wait for Job
        # termination, including its deadline, before touching the profile.
        until = time.monotonic() + 315
        while not self.idle():
            check(time.monotonic() < until and not cancel.wait(1))
        check(not cancel.is_set())
        return self.transport(login_job(image,mode), "arc-pairing", cancel,
            lambda channel,identity: exchange(channel, ["login-v1",mode,*identity],cancel,publish))

    def transport(self, body, hostname, cancel, handler, *, existing=None):
        """Open only a verified single-attempt Job with the expected TLS identity."""
        rt = self.runtime
        key = body["metadata"]["annotations"]["arc.io/spec"]
        uid = str(uuid.UUID(existing[0] if existing else rt.dispatch(body)))
        path = "/" + body["metadata"]["name"]
        until = time.monotonic() + body["spec"]["activeDeadlineSeconds"]
        pod_id = str(uuid.UUID(existing[1])) if existing else None
        while time.monotonic() < until and not cancel.is_set():
            job = rt.request(path)
            check(
                matches(job, body)
                and job["metadata"]["uid"] == uid
                and not terminal(job)
            )
            pods = rt.pods(uid)
            check(len(pods) <= 1)
            if not pods or pods[0]["status"]["phase"] == "Pending":
                cancel.wait(1)
                continue
            pod = pods[0]
            meta = pod["metadata"]
            check(
                meta["namespace"] == rt.namespace
                and pod["status"]["phase"] == "Running"
            )
            check(
                any(
                    owner.get("controller")
                    and owner["uid"] == uid
                    and owner["kind"] == "Job"
                    for owner in meta["ownerReferences"]
                )
            )
            check(matches(pod["spec"], body["spec"]["template"]["spec"]))
            if pod_id is None:
                pod_id = str(uuid.UUID(meta["uid"]))
            check(meta["uid"] == pod_id)
            ip = str(ipaddress.ip_address(pod["status"]["podIP"]))
            try:
                sock = socket.create_connection((ip, 8443), timeout=4)
            except ConnectionRefusedError:
                cancel.wait(0.5)
                continue
            with sock, transfer.context(False).wrap_socket(
                sock, server_hostname=hostname
            ) as channel:
                binding = [key, rt.namespace, uid, pod_id]
                channel.settimeout(max(1, until - time.monotonic()))

                def interrupt():
                    try:
                        channel.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass

                cancel.attach(interrupt)
                try:
                    result = handler(channel, binding)
                finally:
                    cancel.detach()
            while time.monotonic() < until:
                job = rt.request(path)
                check(job and job["metadata"]["uid"] == uid)
                if terminal(job):
                    check(job["status"].get("succeeded") == 1)
                    return result
                time.sleep(0.5)
            break
        raise TimeoutError


class Cancellation(threading.Event):
    def __init__(self):
        super().__init__()
        self.interrupt = None
        self.guard = threading.Lock()
        self.reply_ready = threading.Event()
        self.reply = None

    def attach(self, interrupt):
        with self.guard:
            check(not self.is_set())
            self.interrupt = interrupt

    def detach(self):
        with self.guard:
            self.interrupt = None

    def set(self):
        with self.guard:
            super().set()
            if self.interrupt:
                self.interrupt()


class Pairing:
    def __init__(self, driver, image, clock=time.monotonic):
        self.driver, self.image, self.clock = driver, image, clock
        self.lock = threading.Lock()
        self.handle = self.challenge = self.worker = None
        self.state = "disconnected"
        self.subject = None
        if driver:
            self.start("probe")

    def start(self, mode):
        self.state = {
            "probe": "checking",
            "browser": "connecting",
            "connect": "connecting",
            "disconnect": "disconnecting",
        }[mode]
        self.cancel = Cancellation()
        self.closing = False
        self.method = mode
        # Separate cancellation reference for other signed-in tabs. It cannot
        # read the challenge, submit a callback, or cancel a subsequent login.
        self.attempt = secrets.token_urlsafe(16)
        self.deadline = self.clock() + (360 if mode == "probe" else 300)
        self.handle = secrets.token_urlsafe(32) if mode in ("connect","browser") else None
        self.worker = threading.Thread(target=self.run, args=(mode,), daemon=True)
        self.worker.start()

    def publish(self, data):
        with self.lock:
            check(not self.cancel.is_set())
            self.challenge = data
            if data is None:
                self.state = "checking"

    def run(self, mode):
        state = "error"
        try:
            connected = self.driver.run(self.image, mode, self.cancel, self.publish)
            if mode in ("connect","browser"):
                check(connected and not self.cancel.is_set())
                connected = self.driver.run(
                    self.image, "probe", self.cancel, self.publish
                )
                check(connected)
            if mode == "disconnect":
                check(not connected)
            state = "connected" if connected else "disconnected"
        except Exception:
            # Recheck an abandoned challenge in a separate Job. Never log out
            # automatically or accept a credential racing with cancellation.
            with self.lock:
                recover = (
                    mode in ("connect","browser")
                    and not self.closing
                    and (self.cancel.is_set() or self.challenge is not None)
                )
                if recover:
                    self.cancel = Cancellation()
                    self.challenge = None
                    self.state = "checking"
                    self.deadline = self.clock() + 300
            if recover:
                try:
                    connected = self.driver.run(self.image, "probe", self.cancel, self.publish)
                    if connected is False:
                        state = "disconnected"
                    elif connected:
                        state = "connected"
                except Exception:
                    pass
        with self.lock:
            self.state = "error" if self.cancel.is_set() else state
            self.subject = connected if self.state=="connected" and isinstance(connected,str) else None
            if self.state=="connected" and os.getenv("ARC_RECOVERY")=="1" and not self.subject:
                self.state="error"
            self.challenge = self.worker = None

    def tick(self):
        with self.lock:
            if self.worker and self.clock() >= self.deadline:
                self.cancel.set()
                self.challenge = None

    def close(self):
        with self.lock:
            self.closing = True
            if self.worker:
                self.cancel.set()

    def snapshot(self):
        with self.lock:
            return self.state,self.subject

    def dispatch(self, tick, expected=None):
        # Serialize the scheduler's submit window with device operations.
        # The driver also waits for already-submitted Jobs to terminate.
        with self.lock:
            if self.worker or self.state != "connected" or self.closing:
                return False
            if expected is not None and expected!=(self.state,self.subject):
                return False
            if tick() == "login_required":
                self.state = "disconnected"
            return True

    def call(self, path, body):
        self.tick()
        with self.lock:
            if not self.driver:
                return (200 if path == "/codex/status" else 503), dict(
                    state="disconnected",
                    available=False,
                    reason="Device pairing is unavailable on this release.",
                )
            if path == "/codex/status":
                result = dict(state=self.state, available=self.worker is None)
                if self.state == "connecting" and self.handle and not self.cancel.is_set():
                    if self.cancel.reply_ready.is_set():
                        result["reason"] = "Verifying your ChatGPT sign-in…"
                    else:
                        result.update(attempt=self.attempt, method=self.method)
                if self.state == "checking":
                    result["reason"] = "Checking your Codex profile. ARC waits for previous jobs to finish."
                return 200, result
            if path == "/codex/probe":
                if body != {} or self.worker or self.state != "error":
                    return 409, {}
                self.start("probe")
                return 202, dict(state=self.state, available=False)
            if path in ("/codex/connect","/codex/browser", "/codex/disconnect"):
                if (
                    body != {}
                    or self.worker
                    or (path != "/codex/disconnect" and self.state != "disconnected")
                ):
                    return 409, {}
                self.start(path.split("/")[-1])
                return 202, (
                    dict(handle=self.handle) if self.handle else dict(state=self.state)
                )
            if path=="/codex/callback":
                if (not self.handle or not self.worker or not self.challenge
                    or "browser" not in self.challenge or self.cancel.reply_ready.is_set()
                    or type(body) is not dict or set(body)!={"handle","code","state"}
                    or body["handle"]!=self.handle): return 409,{}
                try:
                    self.cancel.reply=device.callback(self.challenge["browser"],dict(code=body["code"],state=body["state"]))
                except ValueError: return 409,{}
                self.challenge=None
                self.cancel.reply_ready.set()
                return 202,{}
            if path == "/codex/cancel":
                if (not self.handle or not self.worker or self.state != "connecting"
                    or self.cancel.reply_ready.is_set() or self.cancel.is_set()
                    or body not in ({"handle": self.handle}, {"attempt": self.attempt})):
                    return 409, {}
                self.cancel.set()
                self.handle = self.challenge = None
                self.state = "cancelling"
                return 202, dict(state=self.state)
            if not self.handle or body != {"handle": self.handle}:
                return 409, {}
            if path != "/codex/progress":
                return 409, {}
            if not self.worker:
                self.handle = None
            return 200, dict(state=self.state, **(self.challenge or {}))


def configured(image):
    if os.getenv("ARC_DEVICE_LOGIN") != "1":
        return Pairing(None, image)
    check(os.getenv("ARC_ROUTED") == "1" and image)
    tls = ssl.create_default_context(cafile=str(SERVICE / "ca.crt"))
    return Pairing(Driver(Runtime(tls, os.environ["ARC_INFERENCE_NAMESPACE"])), image)
