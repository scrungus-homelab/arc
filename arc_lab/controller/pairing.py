"""One profile per instance. No transport is installed in live controllers."""

import re
import secrets
import threading
import time
import uuid

from .live_jobs import refresh_job
from .storage import digest, encode

ACTIONS = ("/codex/connect", "/codex/progress", "/codex/cancel", "/codex/disconnect")


def login_job(image):
    """Offline candidate only. Current admission deliberately rejects login-v1."""
    operation = str(uuid.uuid4())
    job = refresh_job(image, operation)
    key = digest(encode(["login-v1", operation, image]))
    job["metadata"]["name"] = "arc-login-" + operation
    job["metadata"]["annotations"]["arc.io/spec"] = key
    job["spec"]["activeDeadlineSeconds"] = 300
    job["spec"]["template"]["spec"]["containers"][0]["args"] = ["login-v1", key]
    return job


class Pairing:
    """Driver must lock before start and prove Job exit before releasing the slot."""

    def __init__(self, driver, image, clock=time.monotonic):
        self.driver = driver
        self.image = image
        self.clock = clock
        self.lock = threading.Lock()
        self.handle = None
        self.state = "disconnected"
        if driver:
            driver.stop_orphan()
            if driver.probe():
                self.state = "connected"

    def stop(self, state):
        self.driver.stop_and_wait()
        self.state = state
        self.handle = None

    def expire(self):
        if self.handle and self.clock() >= self.deadline:
            self.stop("error")

    def tick(self):
        with self.lock:
            self.expire()

    def call(self, path, body):
        with self.lock:
            if not self.driver:
                return (200 if path == "/codex/status" else 503), dict(
                    state="disconnected", available=False,
                    reason="Device pairing is unavailable on this release.",
                )
            try:
                self.expire()
                return self.action(path, body)
            except Exception:
                if self.handle:
                    try:
                        self.stop("error")
                    except Exception:
                        # Keep the slot unavailable until a stop is confirmed.
                        self.deadline = 0
                self.state = "error"
                return 503, dict(state="error", reason="Profile unavailable")

    def action(self, path, body):
        if path == "/codex/status":
            return 200, dict(state=self.state, available=True)
        if path in ("/codex/connect", "/codex/disconnect"):
            if body != {} or self.handle:
                return 409, {}
            if path == "/codex/disconnect":
                self.state = "disconnected"
                self.driver.drain_and_logout()
            else:
                if self.state == "connected" or not self.driver.acquire():
                    return 409, {}
                self.handle = secrets.token_urlsafe(32)
                self.deadline = self.clock() + 300
                self.driver.start(login_job(self.image), {
                    "method": "account/login/start", "params": {"type": "chatgptDeviceCode"}
                })
                self.state = "connecting"
                return 202, dict(handle=self.handle)
        elif not self.handle or body != {"handle": self.handle}:
            return 409, {}
        elif path == "/codex/cancel":
            self.stop("disconnected")
        elif path == "/codex/progress":
            event = self.driver.poll()
            if not event:
                return 200, dict(state="pending")
            if event.get("method") == "account/login/completed":
                success = event["params"]["success"] is True
                self.stop("error")
                if success and self.driver.probe():
                    self.state = "connected"
            else:
                result = event["result"]
                if (result["type"] != "chatgptDeviceCode"
                        or result["verificationUrl"] != "https://auth.openai.com/codex/device"
                        or not re.fullmatch("[A-Z0-9-]{4,32}", result["userCode"])):
                    raise ValueError
                return 200, dict(state="connecting", url=result["verificationUrl"],
                                 code=result["userCode"])
        return 200, dict(state=self.state)
