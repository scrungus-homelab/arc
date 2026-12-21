"""Offline journal checks and unauthenticated connectivity. No prompt or profile data in output."""

import http.client
import sqlite3
from pathlib import Path

CATEGORIES = {
    "proxy": ("proxy error", "tunnel", "proxy connect"),
    "dns": ("dns error", "name resolution", "name or service not known"),
    "tls": ("certificate error", "certificate verify", "invalid peer certificate"),
    "timeout": ("timed out", "deadline has elapsed"),
    "transport": (
        "failed to connect",
        "connection refused",
        "connection reset",
        "error sending request",
    ),
    "model": (
        "model is not supported",
        "model is not available",
        "unsupported model",
        "not supported when using",
    ),
    "quota": ("usage limit", "too many requests", "rate limit"),
    "login": (
        "unauthorized",
        "401 unauthorized",
        "refresh token",
        "authentication failed",
    ),
    "forbidden": ("403 forbidden", "access denied"),
    "configuration": (
        "invalid configuration",
        "unexpected argument",
        "unknown variant",
        "failed to parse",
    ),
}


def categories(message):
    text = str(message).lower()
    return sorted(k for k, words in CATEGORIES.items() if any(w in text for w in words))


def check():
    result = {}
    try:
        conn = http.client.HTTPSConnection("arc-provider", 3128, timeout=8)
        conn.set_tunnel("chatgpt.com", 443)
        conn.request("HEAD", "/")
        result["http"] = conn.getresponse().status
        conn.close()
    except OSError as exc:
        result["http"] = type(exc).__name__
    result["pending"] = Path("/profile/turns/pending").exists()
    result["logs"] = []
    for path in Path("/profile/private").glob("logs_*.sqlite"):
        try:
            with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
                found = set()
                for row in db.execute("select * from logs order by id desc limit 1000"):
                    found.update(categories(row))
                result["logs"].append(sorted(found))
        except sqlite3.Error:
            result["logs"].append("unavailable")
    return result
