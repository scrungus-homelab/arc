"""Reject literal disclosures without rewriting code or evidence."""

import base64


def contains(data, values, *, binary=False):
    if not values or not data:
        return False
    if binary:
        for name, encoded in data.items():
            raw = base64.b64decode(encoded, validate=True)
            if any(v in name or v.encode() in raw for v in values.values()):
                return True
        return False
    if isinstance(data, dict):
        return any(contains(k, values) or contains(v, values) for k, v in data.items())
    if isinstance(data, list):
        return any(contains(item, values) for item in data)
    return isinstance(data, str) and any(value in data for value in values.values())
