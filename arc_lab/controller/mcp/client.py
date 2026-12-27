"""Runtime-only HTTPS client. No proxy discovery, redirects or caller-selected URL."""

import http.client
import json
import ssl
import time

from . import registry


def post(config, body, *, debug=False):
    ctx = ssl.create_default_context(cadata=config["ca"])
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    client = http.client.HTTPSConnection(
        config["host"],
        8446,
        context=ctx,
        timeout=1 if debug else (45 if body.get("name") == "campaign.shell" else 10),
    )
    try:
        client.request(
            "POST",
            "/debug" if debug else "/turn",
            json.dumps(body, allow_nan=False).encode(),
            {
                "Authorization": "Bearer " + config["token"],
                "Content-Type": "application/json",
            },
        )
        response = client.getresponse()
        raw = response.read(32769)
        if response.status != 200 or len(raw) > 32768:
            raise ValueError("turn API unavailable")
        return json.loads(raw)
    finally:
        client.close()


def chat_read(config, body):
    """Retry only read-only chat tools while their controller reconnects."""
    if config.get("profile") not in ("chat", "chat_knowledge", "chat_draft"):
        raise ValueError("Expected chat profile")
    if body.get("name") in ("campaign.shell", "environment.request"):
        # Even a lost reply can correspond to a completed network operation.
        return post(config, body)
    deadline = time.monotonic() + 50
    while True:
        try:
            result = post(config, body)
            if result.get("error") != "Repository turn expired.":
                return result
        except (OSError, http.client.HTTPException):
            if time.monotonic() >= deadline:
                raise
        if time.monotonic() >= deadline:
            return {"error": "Repository unavailable during reconnection."}
        time.sleep(1)


def ready(config):
    """The Job can start a few seconds before its UID is durably observed."""
    deadline = time.monotonic() + 20
    while True:
        try:
            body = {"ready": True}
            if config.get("environment"):
                body["environment"] = True
            reply = post(config, body)
            if reply.get("ready") is True:
                if reply.get("contract") != registry.contract():
                    raise RuntimeError("incompatible ARC tool contract")
                if config.get("environment"):
                    if not reply.get("environment"):
                        raise RuntimeError("Agent environment unavailable")
                    return reply["environment"], reply["hosts"]
                return {}
        except (OSError, ValueError, http.client.HTTPException):
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("turn API unavailable")
        time.sleep(1)


def upload(config, files):
    # One retry is safe because the server compares the whole attempt inventory.
    try:
        return post(config, dict(outputs=files))
    except (OSError, ValueError, http.client.HTTPException):
        return post(config, dict(outputs=files))
