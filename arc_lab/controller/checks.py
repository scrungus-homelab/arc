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


FAMILY = "repository.check.v1"


def validate_probe(check, changes):
    workspace.require(
        isinstance(check, dict)
        and set(check) == {"path", "test", "value", "positive", "negative"}
    )
    workspace.require(len(workspace.encode(check)) <= 8192)
    rule = {k: check[k] for k in ("path", "test", "value")}
    validate([rule])
    workspace.require(rule["path"] in changes)
    for key in ("positive", "negative"):
        workspace.require(isinstance(check[key], str) and check[key].strip())
    return rule


def probe(request):
    """A diagnostic never returns a publication verdict or executes candidate code."""
    params = request["measurement"]
    workspace.require(
        params["family"] == FAMILY
        and set(params) == {"family", "check", "implementation_digest"}
    )
    record = dict(base=request["base"], changes=request["changes"])
    workspace.require(
        workspace.digest(workspace.encode(record)) == params["implementation_digest"]
    )
    check = params["check"]
    rule = validate_probe(check, request["changes"])
    files = request["files"]
    after = validate_changes(files, request["changes"], request["paths"])
    path = rule["path"]
    evidence = dict(
        samples=1,
        baseline_errors=int(not matches(rule, files.get(path))),
        candidate_errors=int(not matches(rule, after.get(path))),
        good_errors=int(not matches(rule, check["positive"])),
        broken_errors=int(not matches(rule, check["negative"])),
    )
    return dict(
        operation=request["operation"],
        role="grade",
        binding=workspace.digest(workspace.encode(request)),
        verdict="measured",
        evidence=evidence,
    )


def valid_evidence(e):
    workspace.require(
        isinstance(e, dict)
        and set(e)
        == {
            "samples",
            "baseline_errors",
            "candidate_errors",
            "good_errors",
            "broken_errors",
        }
    )
    workspace.require(
        all(type(v) is int and v in (0, 1) for v in e.values()) and e["samples"] == 1
    )
    return e["good_errors"] == 0 and e["broken_errors"] == 1


def grade(request):
    if "measurement" in request:
        return probe(request)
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


def isolated_grade(request):
    # Only the isolated job invokes installed code. The controller may replay
    # ordinary file checks, but must never execute a campaign program.
    program = request.get("criteria", {}).get("program")
    if "measurement" in request or not program:
        return grade(request)
    from . import evaluator_runner

    files = request["files"]
    candidate = validate_changes(files, request["changes"], request["paths"])

    def select(tree):
        return {k: tree[k] for k in program["paths"] if k in tree}

    binding = workspace.digest(workspace.encode(request))
    try:
        result = evaluator_runner.run(
            program["source"], select(files), select(candidate)
        )
    except Exception:
        result = {
            "verdict": "failed",
            "evidence": {"error": "Evaluator execution failed"},
        }
    return dict(operation=request["operation"], role="grade", binding=binding, **result)


@mounted.private_output()
def main():
    import sys

    isolate()
    mode, key = sys.argv[1:]
    workspace.require(mode == "mounted-v1")
    request = mounted.read(key, ("grade",))
    Path("/dev/termination-log").write_bytes(
        mounted.write(key, isolated_grade(request))
    )


if __name__ == "__main__":
    main()
