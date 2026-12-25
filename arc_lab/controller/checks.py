"""Portable personal evaluator. No shell, repository imports or executable hooks."""

import json
from pathlib import Path

from . import mounted, workspace
from .repository import _path, validate_changes


def validate(rules):
    if (
        not isinstance(rules, list)
        or not 1 <= len(rules) <= 32
        or len(workspace.encode(rules)) > 8192
    ):
        raise ValueError("Supply 1–32 evaluator checks within 8 KiB.")
    for rule in rules:
        if not isinstance(rule, dict) or set(rule) != {"path", "test", "value"}:
            raise ValueError("Each check needs path, test and value.")
        _path(rule["path"])
        if rule["test"] not in ("contains", "equals", "excludes", "json-equals"):
            raise ValueError("Use contains, equals, excludes or json-equals.")
        if not isinstance(rule["value"], str) or not rule["value"].strip():
            raise ValueError("Each expected value must be nonempty text.")
        if rule["test"] == "json-equals":
            canonical(rule["value"])
    return rules


def canonical(text):
    try:
        return json.dumps(json.loads(text), sort_keys=True, allow_nan=False)
    except (RecursionError, ValueError) as exc:
        raise ValueError("Expected valid JSON.") from exc


def matches(rule, text):
    if text is None:
        return False
    value = rule["value"]
    if rule["test"] == "contains":
        return value in text
    if rule["test"] == "excludes":
        return value not in text
    if rule["test"] == "equals":
        return text == value
    try:
        return canonical(text) == canonical(value)
    except ValueError:
        return False


def grade(request):
    rules = validate(request["criteria"]["checks"])
    files = request["files"]
    changes = request["changes"]
    candidate = validate_changes(files, changes, request["paths"])
    results = [
        dict(
            path=r["path"], test=r["test"], passed=matches(r, candidate.get(r["path"]))
        )
        for r in rules
    ]
    return dict(
        operation=request["operation"],
        role="grade",
        binding=workspace.digest(workspace.encode(request)),
        verdict="passed" if all(r["passed"] for r in results) else "failed",
        evidence={"checks": results},
    )


def isolate():
    import errno
    import socket

    mounted.isolate_network()
    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        try:
            with socket.socket(socket.AF_INET, kind):
                raise RuntimeError("evaluator socket filter missing")
        except PermissionError as exc:
            workspace.require(exc.errno == errno.EPERM)


@mounted.private_output()
def main():
    import sys

    isolate()
    mode, key = sys.argv[1:]
    workspace.require(mode == "mounted-v1")
    request = mounted.read(key, ("grade",))
    Path("/dev/termination-log").write_bytes(mounted.write(key, grade(request)))


if __name__ == "__main__":
    main()
