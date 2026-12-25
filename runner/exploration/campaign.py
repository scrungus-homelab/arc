"""Scripted agents for the disposable Live controller fixture. No inference."""

import hashlib
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from arc_lab.controller import session

from .benchmark import BASE, TRIAL, REFINED, run, workload


def link(node, relation):
    return dict(target=node["id"], relation=relation)


def direct(packet):
    nodes = packet["context"]["nodes"]
    # The final review can run with only one turn left in the budget.
    if any(n["kind"] == "acceptance" for n in nodes):
        return dict(
            report="Direct bisection passed. No further work is needed.", actions=[]
        )
    known = {n["title"]: n for n in nodes}
    if "Preprocessing cost" not in known:
        return dict(
            report="Compare preprocessing with exploiting the existing input order.",
            actions=[
                dict(
                    kind="hypothesis",
                    title="Preprocess",
                    body="Sorting per query can beat scanning.",
                ),
                dict(
                    kind="hypothesis",
                    title="Reuse order",
                    body="Input order already permits direct bisection.",
                ),
                dict(
                    kind="investigation",
                    title="Inspect ordering",
                    body="Check monotonicity and duplicates.",
                    priority=1,
                ),
                dict(
                    kind="investigation",
                    title="Sort then search",
                    body="Measure sorting and bisection together.",
                    priority=5,
                ),
            ],
        )
    loss = known["Preprocessing cost"]
    evidence = json.loads(loss["body"])
    if evidence["candidate"] <= evidence["baseline"]:
        return dict(
            report="Preprocessing did not regress. Check whether this holds on larger inputs.",
            actions=[
                dict(
                    kind="investigation",
                    title="Replicate on larger inputs",
                    body="Scale the workload before generalising.",
                    priority=5,
                    links=[link(loss, "motivated_by")],
                )
            ],
        )
    if "Input profile" not in known:
        return dict(
            report="Preprocessing regressed. Investigate whether sorting is necessary before further edits.",
            actions=[
                dict(
                    kind="summary",
                    title="Reconsider sorting",
                    body=loss["body"],
                    links=[link(loss, "derived_from")],
                )
            ],
        )
    profile = known["Input profile"]
    if not json.loads(profile["body"])["ordered"]:
        raise AssertionError("unsorted workload, cannot reuse ordering")
    parent = next(n for n in nodes if n["kind"] == "implementation")
    return dict(
        report="Reuse the rejected search kernel and omit sorting on ordered inputs.",
        actions=[
            dict(
                kind="investigation",
                title="Direct bisection",
                body="Remove the redundant sort, retaining first-match handling.",
                links=[link(loss, "combines"), link(profile, "combines")],
                priority=5,
                lineage=parent["id"],
            )
        ],
    )


def investigate(packet):
    """Use the same snapshot staging and filesystem diff as native workers."""
    files = packet["snapshot"]["files"]
    with (
        tempfile.TemporaryDirectory() as directory,
        patch.object(session, "WORK", Path(directory)),
    ):
        session.stage(files)
        value = experiment(packet)
        for name, text in value["changes"].items():
            session.workspace_path(name).write_text(text)
        return dict(session.collect(files, value["report"]), actions=value["actions"])


def experiment(packet):
    task = packet["plan"]["title"]
    files = packet["snapshot"]["files"]
    known = {n["title"]: n for n in packet["context"]["nodes"]}
    if task == "Inspect ordering":
        if files != BASE:
            raise AssertionError("unsuccessful trial leaked into the incumbent")
        samples = [rows for rows, _ in workload(64)]
        profile = dict(
            ordered=all(sorted(row) == row for row in samples),
            duplicates=sum(len(row) - len(set(row)) for row in samples),
        )
        return dict(
            report="Measured ordering on the exploratory workload.",
            changes={},
            actions=[
                dict(
                    kind="finding",
                    title="Input profile",
                    body=json.dumps(profile),
                    links=[link(known["Reuse order"], "supports")],
                )
            ],
        )
    if task == "Sort then search":
        changes = TRIAL.copy()
        title = "Preprocessing cost"
        links = [link(known["Preprocess"], "contradicts")]
    elif task == "Direct bisection":
        if files != TRIAL:
            raise AssertionError("failed lineage was not restored")
        changes = {"search.py": REFINED["search.py"]}
        title = "Direct search cost"
        links = [link(known["Reuse order"], "supports")]
    else:
        raise AssertionError(task)
    baseline = run(BASE, 64)
    candidate = run(files | changes, 64)
    if candidate["answers"] != baseline["answers"]:
        raise AssertionError("worker regression")
    measurement = dict(
        baseline=baseline["comparisons"],
        candidate=candidate["comparisons"],
        cpu_ns=baseline["cpu_ns"] + candidate["cpu_ns"],
    )
    return dict(
        report=f"Exploratory comparisons at scale 64: {measurement}",
        changes=changes,
        actions=[
            dict(kind="finding", title=title, body=json.dumps(measurement), links=links)
        ],
    )


def grade(request):
    """Fresh processes, larger workload and a separate membership oracle."""
    expected = [target in rows for rows, targets in workload(257) for target in targets]
    baseline = run(BASE, 257)
    candidate = run(request["files"] | request["changes"], 257)
    correct = expected == candidate["answers"] == baseline["answers"]
    passed = correct and candidate["comparisons"] < baseline["comparisons"]
    return dict(
        verdict="passed" if passed else "failed",
        evidence=dict(
            correct=correct,
            queries=len(expected),
            scale=257,
            cpu_ns=baseline["cpu_ns"] + candidate["cpu_ns"],
            incumbent=baseline["comparisons"],
            candidate=candidate["comparisons"],
        ),
    )


class OfflineJobs:
    def __init__(self, connection):
        self.connection = connection
        self.dispatched = {}
        self.pending = False

    def dispatch(self, body):
        uid = body["metadata"]["name"]
        if uid in self.dispatched:
            raise AssertionError("duplicate dispatch")
        self.dispatched[uid] = body
        return uid

    def observe(self, body, uid):
        if self.dispatched[uid] != body:
            raise AssertionError("request changed during recovery")
        request = body["request"]
        role = request["role"]
        if role == "grade" and not self.pending:
            self.pending = True
            return "submitted", uid, None
        result = dict(
            operation=request["operation"],
            role=role,
            binding=hashlib.sha256(session.encode(request)).hexdigest(),
        )
        if role == "grade":
            result.update(grade(request))
        else:
            agent = {"mastermind": direct, "worker": investigate}[role]
            from arc_lab.controller.mcp import registry, operations

            value = agent(request["packet"])
            db = self.connection()
            with db.transaction():
                turn = db.execute(
                    "SELECT campaign,operation,spec FROM arc_work WHERE operation=%s",
                    (request["operation"],),
                ).fetchone()
                turn["role"] = role
                for i, item in enumerate(value.pop("actions")):
                    kind = item.pop("kind")
                    name = (
                        "investigations.create"
                        if kind == "investigation"
                        else "research.record_" + kind
                    )
                    registry.check(role, name, dict(item, request_id=str(i)))
                    operations.mutate(db, turn, name, item)
            # Synthetic ledger units exercise settlement only.
            result.update(
                value=value,
                state="finished",
                input_tokens=2,
                output_tokens=1,
                receipt=result["binding"],
                synthetic=True,
            )
        return "completed", uid, result



def simulate_jobs(executor):
    """Use in-memory requests for the isolated CPU rehearsal. No Kubernetes client."""
    def prepare(db, work, request, image):
        return dict(metadata=dict(name=request["role"]+"-"+request["operation"]), request=request)

    def poll(leader, runtime, work, role, request, body, uid, existing, observe_only):
        if not existing:
            uid = runtime.dispatch(body)
        return body["request"], runtime.observe(body, uid)

    executor.prepare_job = prepare
    executor.poll_job = poll
