"""GitHub transport for the trusted publisher. No user OAuth credentials."""
import http.client
import json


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
