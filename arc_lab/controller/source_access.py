"""Recover source authority from a settled campaign message, independent of model output."""

import re
from dataclasses import dataclass

from . import agent_env, chat, tailnet


@dataclass(frozen=True)
class Access:
    workspace: str
    campaign: str
    request: str
    destination: tailnet.Destination
    credentials: tuple


# Explicit instructions are anchored to the author's own message. Quoted examples,
# prior replies and repository context never select a secret or endpoint.
_INSTRUCTION = re.compile(
    r"(?i:(?:please )?use (?:secrets? )?)"
    r"(?P<keys>[A-Z][A-Z0-9_]*(?:(?:, | and )[A-Z][A-Z0-9_]*)*)"
    r"(?i: to (?:connect to|read from) )"
    r"(?P<host>\[[0-9A-Fa-f:]+\]|[a-zA-Z0-9.-]+?)"
    r"(?::| on port )(?P<port>[0-9]{1,5})(?=$|[.,](?:\s|$)|\n)"
)


def bind(db, campaign, request, status):
    """Pin the exact initiating request and secret versions. Never return any value."""
    workspace = chat.audience()
    if not agent_env.enabled():
        raise PermissionError("Workspace secrets unavailable")
    row = db.execute(
        """SELECT m.body, m.created FROM arc_message m
           JOIN arc_chat t ON t.id=m.thread JOIN arc_campaign c ON c.name=t.campaign
           JOIN arc_usage u ON u.campaign=c.name AND u.operation='chat:'||m.request::text
           WHERE u.role='chat' AND u.receipt=m.receipt AND u.tokens=m.tokens AND m.tokens>0
           AND t.project->>'id' IS NOT DISTINCT FROM c.github_project->>'id'
           AND m.request=%s AND t.audience=%s AND t.campaign=%s
           AND m.kind='question' AND m.state='answered' AND m.receipt IS NOT NULL
           AND m.stop_reason IS NULL AND c.desired <> 'stopped' AND NOT c.identity_hold
           AND t.repository=c.repository AND t.binding=c.name""",
        (request, workspace, campaign),
    ).fetchone()
    if not row:
        # A private file is handled before the bot dispatches a model turn.
        row = db.execute(
            """SELECT j.instruction AS body,j.created FROM arc_dataset_job j
                JOIN arc_audit a ON a.request=j.request::text AND a.campaign=j.campaign
                JOIN arc_campaign c ON c.name=j.campaign
                WHERE j.request=%s AND j.campaign=%s AND j.audience=%s
                AND a.source='unix-assistant' AND a.action='source_file'
                AND j.state IN ('queued','reading') AND NOT c.identity_hold AND c.desired='paused'""",
            (request, campaign, workspace),
        ).fetchone()
    if not row or not (match := _INSTRUCTION.match(row["body"])):
        raise PermissionError("Need a direct source instruction in this campaign")
    names = re.split(", | and ", match["keys"])
    if (
        len(names) > 16
        or len(set(names)) != len(names)
        or not all(map(agent_env.valid, names))
    ):
        raise PermissionError("Invalid source secret references")
    host = match["host"].removeprefix("[").removesuffix("]")
    destination = tailnet.resolve(status, host, int(match["port"]))
    refs = db.execute(
        """SELECT id::text, name, version FROM arc_secret
           WHERE name=ANY(%s) AND changed <= %s ORDER BY name""",
        (names, row["created"]),
    ).fetchall()
    if len(refs) != len(names):
        raise PermissionError("Missing or changed source credential")
    credentials = tuple((s["id"], s["name"], s["version"]) for s in refs)
    return Access(workspace, campaign, str(request), destination, credentials)


def reader_values(db, grant, status):
    """Recheck before a private reader launch. Do not extend ordinary shell grants."""
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(%s)", (agent_env.LOCK,))
        current = bind(db, grant.campaign, grant.request, status)
        if current != grant:
            raise PermissionError("Source access changed")
        values = {}
        for key, name, version in current.credentials:
            row = db.execute(
                "SELECT * FROM arc_secret WHERE id=%s AND name=%s AND version=%s",
                (key, name, version),
            ).fetchone()
            if not row:
                raise PermissionError("Missing source credential")
            values[name] = agent_env.decrypt(row)
        return values
