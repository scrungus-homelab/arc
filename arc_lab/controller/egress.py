"""Short-lived host grants for the workspace CONNECT proxy."""

import base64
import hmac
import os
import re
import time

LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
DOMAIN = re.compile(rf"(?:{LABEL}\.)+[a-z]{{2,63}}")


def validate(hosts):
    if (
        type(hosts) is not list
        or len(hosts) > 8
        or any(
            not isinstance(host, str)
            or len(host) > 253
            or not DOMAIN.fullmatch(host)
            or host.endswith(
                (".lab", ".local", ".localhost", ".internal", ".arpa", ".svc")
            )
            for host in hosts
        )
        or len(set(hosts)) != len(hosts)
        or len(",".join(hosts)) > 500
    ):
        raise ValueError(
            "Use up to eight distinct public DNS names, 500 characters total."
        )
    return sorted(hosts)


def signature(payload):
    key = bytes.fromhex(os.environ["ARC_EGRESS_KEY"])
    if len(key) != 32:
        raise ValueError("Invalid proxy key")
    return hmac.digest(key, payload, "sha256").hex()


def ticket(hosts, attempt, *, public=False):
    names = ",".join(validate(hosts))
    if public:
        if names:
            raise ValueError("Conflicting HTTPS scope")
        names = "*"
    payload = f"{int(time.time())+420}:{attempt}:{names}".encode()
    return (
        base64.urlsafe_b64encode(payload).decode().rstrip("=")
        + "."
        + signature(payload)
    )


def allows(host, header):
    try:
        if not header.startswith("Basic ") or not os.getenv("ARC_EGRESS_KEY"):
            return False
        user, token = base64.b64decode(header[6:], validate=True).decode().split(":", 1)
        encoded, sig = token.split(".")
        payload = base64.urlsafe_b64decode(encoded + "===")
        if user != "arc" or not hmac.compare_digest(signature(payload), sig):
            return False
        expires, _, names = payload.decode().split(":")
        if time.time() >= int(expires):
            return False
        validate([host])
        return names == "*" or host in names.split(",")
    except (TypeError, ValueError):
        return False
