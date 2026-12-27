"""Run an agent command under its existing turn grant, outside DB transactions."""

import os

from ...environment_recipe import Tool, recipe, shell_environment
from .. import agent_env, environments, peer_relay, secret_filter
from ..storage import encode
from ..workspace import require
from . import registry


def question(db, active):
    return db.execute(
        """SELECT 1 FROM arc_message m JOIN arc_chat t ON m.thread=t.id
           JOIN arc_campaign c ON c.name=t.campaign
           WHERE m.request=%s AND m.kind='question' AND c.desired IN ('running','paused')
           AND NOT c.identity_hold AND t.campaign=%s""",
        (active["request"], active["campaign"]),
    ).fetchone()


def project_files(paths, read, values):
    from .. import repository, repository_tools

    files = {}
    for path in paths:
        require(path not in files and repository_tools.eligible(repository._path(path)))
        result = read({"path": path, "limit": repository_tools.MAX_BROWSE_TEXT})
        require(result.get("path") == path and result.get("next_offset") is None)
        files[path] = result["text"]
        require(len(encode(files)) <= 4 << 20)
    require(not secret_filter.contains(files, values))
    return files


def run(db, token, body, active=None):
    from .api import chat_grant, research_turn

    require(set(body) == {"name", "arguments"} and len(encode(body)) <= 65536)
    if active:
        require(active["campaign"] and question(db, active))
        campaign = active["campaign"]
        role = "chat_knowledge"
        base = os.environ["ARC_SUBSCRIPTION_IMAGE"]
    else:
        turn = research_turn(db, token, lock=False)
        require(
            turn
            and not turn["cancel_reason"]
            and turn["calls"] < 128
            and turn["bytes"] <= 1024 * 1024 - 32768
        )
        campaign = turn["campaign"]
        role = registry.profile(turn["role"], turn["spec"])
        base = turn["spec"]["live"]["image"]
    args = body["arguments"]
    registry.check(role, body["name"], args)
    values = agent_env.resolve(db, campaign)
    require(not secret_filter.contains(body, values))
    generation = environments.current(db, campaign)
    if generation["epoch"] and generation["base"] != base:
        return dict(error="Campaign environment is rebuilding.")
    if (
        not active
        and turn["spec"].get("environment", {}).get("epoch", 0) != generation["epoch"]
    ):
        return dict(error="Environment replaced. Use the next turn.")

    def authorized():
        if active:
            if chat_grant(db, token) != active or not question(db, active):
                return False
        else:
            current = research_turn(db, token, lock=False)
            if (
                not current
                or current["attempt"] != turn["attempt"]
                or current["cancel_reason"]
            ):
                return False
        return (
            agent_env.resolve(db, campaign) == values
            and environments.current(db, campaign)["epoch"] == generation["epoch"]
        )

    from .. import repository_tools

    def read(options):
        if active:
            return repository_tools.chat_read(
                active["request"], active["revision"], "repository.read", options
            )
        return repository_tools.research_read(turn, "repository.read", options)

    try:
        files = project_files(args.get("files", []), read, values)
    except (ValueError, KeyError):
        return dict(
            error="Check file paths, read permissions and combined size. No command started."
        )
    packet = dict(
        files=files,
        campaign=campaign,
        script=args["script"],
        environment=shell_environment(generation["inventory"]) | values,
        recipe=(
            recipe(base, [Tool(**t) for t in generation["inputs"]])
            if generation["epoch"]
            else None
        ),
        image=environments.image_for(
            dict(live=dict(image=base), environment=generation)
        ),
    )
    try:
        result = peer_relay.exchange(packet, authorized)
    except (OSError, ValueError):
        return dict(error="Shell interrupted. Verify effects before retrying.")
    if not authorized():
        return dict(error="Turn expired or access changed.")
    if secret_filter.contains(result, values):
        return dict(error="Command output contained a secret and was withheld.")
    if len(encode(result)) > 32768:
        return dict(error="Select a smaller result.")
    return result


def install(db, token, active, body):
    """The environment queue deduplicates identical builds by recipe and epoch."""
    from .api import chat_grant

    campaign = active["campaign"]
    with db.transaction():
        db.execute("SET LOCAL statement_timeout='4s'")
        db.execute(
            "SELECT name FROM arc_campaign WHERE name=%s FOR UPDATE", (campaign,)
        )
        require(chat_grant(db, token) == active and question(db, active))
        require(not secret_filter.contains(body, agent_env.resolve(db, campaign)))
        turn = dict(
            campaign=campaign,
            role="chat",
            spec=dict(live=dict(image=os.environ["ARC_SUBSCRIPTION_IMAGE"])),
        )
        try:
            return environments.write(db, turn, body["name"], body["arguments"])
        except ValueError as error:
            if str(error).startswith("Review Allowed HTTPS hosts for "):
                return dict(error=str(error))
            raise
