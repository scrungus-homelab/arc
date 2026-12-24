"""Wire contract shared by the trusted controller and the stdio bridge."""

import copy
import hashlib
import json
import sys

BOTH = ("mastermind", "worker")
DIRECTOR = ("mastermind",)
WORKER = ("worker",)
TOOLS = {}
ID = dict(type="integer", minimum=1, maximum=2**63 - 1)
OFFSET = dict(ID, minimum=0)
TEXT = dict(type="string", minLength=1, maxLength=12000)
NAME = dict(TEXT, maxLength=300)
IDS = dict(type="array", items=ID, maxItems=16)
PRIORITY = dict(type="integer", minimum=-1000, maximum=1000)
LINKS = dict(
    type="array",
    maxItems=24,
    items=dict(
        type="object",
        properties=dict(target=ID, relation=dict(NAME, maxLength=48)),
        required=["target", "relation"],
        additionalProperties=False,
    ),
)


def output_schema(name, write):
    if write:
        fields = dict(status="string", id="integer", revision="integer")
    elif name == "investigations.list":
        fields = dict(items="array", next_before=["integer", "null"])
    elif name == "artifacts.list":
        fields = dict(files="array", next_before=["integer", "null"])
    elif name == "artifacts.read":
        fields = dict(text="string", next_offset=["integer", "null"])
    elif name == "research.get_implementation":
        fields = dict(
            paths="array",
            deleted="boolean",
            text="string",
            next_offset=["integer", "null"],
        )
    elif name == "research.compare_results":
        fields = dict(
            results="array", mismatched="array", missing="array", warning="string"
        )
    else:
        fields = dict(
            matches="array",
            node="object",
            artifact=["object", "null"],
            provenance="object",
            file_count="integer",
            edges="array",
            next_offset="integer",
            next_before="integer",
            edges_truncated="boolean",
            retry_neighbours="boolean",
        )
    return dict(
        type="object",
        properties={k: dict(type=v) for k, v in fields.items()},
        additionalProperties=False,
    )


def define(name, description, fields, required=(), roles=BOTH, write=False):
    if write:
        fields = dict(fields, request_id=dict(NAME, maxLength=96))
        required = (*required, "request_id")
        description += (
            " Use a unique request_id. Retry identical requests with the same ID."
        )
    schema = dict(
        type="object",
        properties=fields,
        required=list(required),
        additionalProperties=False,
    )
    TOOLS[name] = (
        roles,
        write,
        dict(
            name=name,
            description=description,
            inputSchema=schema,
            outputSchema=output_schema(name, write),
        ),
    )


define(
    "research.search",
    "Search campaign history. Continue with next_before.",
    dict(query=dict(TEXT, maxLength=500), before=ID),
    ["query"],
)
for name, desc, args in (
    (
        "get_node",
        "Read a research node. Continue with next_offset.",
        dict(offset=OFFSET),
    ),
    (
        "get_related",
        "Traverse links to a research node. Continue with next_before.",
        dict(before=ID),
    ),
    ("get_evidence", "Read permitted provenance and verdict for a node.", {}),
    (
        "get_implementation",
        "List changed paths or read a scoped text change by path.",
        dict(path=NAME, offset=OFFSET),
    ),
):
    define("research." + name, desc, dict(node=ID, **args), ["node"])
define(
    "research.compare_results",
    "Compare two evaluation verdicts and flag incompatible inputs.",
    dict(left=ID, right=ID),
    ["left", "right"],
)
define(
    "investigations.list",
    "List work and revisions, newest first.",
    dict(before=ID, status=NAME),
)
define(
    "artifacts.list",
    "List supporting files attached to a worker report.",
    dict(report_id=ID, before=ID),
    ["report_id"],
)
define(
    "artifacts.read",
    "Read an untrusted text excerpt by output ID. Offsets count characters.",
    dict(id=ID, offset=OFFSET, limit=dict(ID, maximum=4096)),
    ["id"],
)
define(
    "artifacts.cite_input",
    "Cite a sealed handoff file after successful completion.",
    dict(name=NAME),
    ["name"],
    WORKER,
    True,
)
for kind in (
    "finding",
    "question",
    "hypothesis",
    "decision",
    "failed_approach",
    "summary",
):
    define(
        "research.record_" + kind,
        "Record a "
        + kind.replace("_", " ")
        + " with optional links to existing nodes.",
        dict(title=NAME, body=TEXT, links=LINKS),
        ["title", "body"],
        DIRECTOR if kind == "summary" else BOTH,
        True,
    )
define(
    "investigations.create",
    "Queue an investigation as director, or propose a linked follow-up as worker. Only directors may attach output IDs.",
    dict(
        title=NAME,
        body=TEXT,
        reason=TEXT,
        priority=PRIORITY,
        lineage=ID,
        replicates=ID,
        combine=IDS,
        links=LINKS,
        artifact_ids=dict(IDS, maxItems=64),
    ),
    ["title", "body"],
    write=True,
)
define(
    "investigations.reprioritise",
    "Change queued priority at the listed revision.",
    dict(id=ID, expected_revision=OFFSET, priority=PRIORITY),
    ["id", "expected_revision", "priority"],
    DIRECTOR,
    True,
)
define(
    "investigations.exhaust",
    "Close a queued direction at the listed revision.",
    dict(id=ID, expected_revision=OFFSET, body=TEXT),
    ["id", "expected_revision", "body"],
    DIRECTOR,
    True,
)
define(
    "campaign.conclude",
    "Recommend stopping on successful completion.",
    dict(body=TEXT),
    ["body"],
    DIRECTOR,
    True,
)
define(
    "upstream.recommend",
    "Recommend an action against the observed upstream revision on successful completion.",
    dict(
        choice=dict(NAME, enum=["merge", "adapt", "delegate", "defer"]),
        main=NAME,
        body=TEXT,
    ),
    ["choice", "main", "body"],
    DIRECTOR,
    True,
)


def catalog(role):

    tools = [copy.deepcopy(spec) for roles, _, spec in TOOLS.values() if role in roles]
    if role == "worker":
        for spec in tools:
            if spec["name"] == "investigations.create":
                fields = spec["inputSchema"]["properties"]
                for field in ("priority", "artifact_ids", "combine", "reason"):
                    fields.pop(field)
    return tools


def contract():
    data = json.dumps(
        [catalog(role) for role in BOTH], sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(data.encode()).hexdigest()


def validate(schema, value):
    kind = schema["type"]
    if kind == "object":
        fields = schema["properties"]
        if (
            type(value) is not dict
            or value.keys() - fields.keys()
            or not set(schema["required"]) <= value.keys()
        ):
            raise ValueError("invalid fields")
        for k, v in value.items():
            validate(fields[k], v)
    elif kind == "array":
        if type(value) is not list or len(value) > schema["maxItems"]:
            raise ValueError("invalid array")
        for v in value:
            validate(schema["items"], v)
    elif kind == "integer":
        if (
            type(value) is not int
            or not schema["minimum"] <= value <= schema["maximum"]
        ):
            raise ValueError("invalid integer")
    elif (
        type(value) is not str
        or not value.strip()
        or "\x00" in value
        or len(value) > schema["maxLength"]
        or ("enum" in schema and value not in schema["enum"])
    ):
        raise ValueError("invalid text")
    else:
        value.encode()


def check(role, name, args):
    if name not in TOOLS or role not in TOOLS[name][0]:
        raise ValueError("tool unavailable")
    _, write, spec = TOOLS[name]
    validate(spec["inputSchema"], args)
    if role == "worker" and args.keys() & {
        "artifact_ids",
        "priority",
        "combine",
        "reason",
    }:
        raise ValueError("director only")
    return write


def launcher(role):
    names = [item["name"] for item in catalog(role)]
    settings = [
        "command=" + json.dumps(sys.executable),
        'args=["-I","-B","/opt/arc/mcp_stdio.py"]',
        "required=true",
        "enabled_tools=" + json.dumps(names),
    ]
    # Assign the table as one TOML value. Dots in tool names are literal.
    settings.append(
        "tools={"
        + ",".join(json.dumps(n) + '={approval_mode="approve"}' for n in names)
        + "}"
    )
    return [arg for setting in settings for arg in ("-c", "mcp_servers.arc." + setting)]
