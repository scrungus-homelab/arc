"""Durable transitions for the trusted environment provisioning worker.

Only short transactions touch PostgreSQL. No model, compiler or container
runtime runs in the controller. A dead worker loses its claim after 15 minutes.
"""

from uuid import uuid4

from psycopg.types.json import Jsonb

from ..environment_recipe import Tool, recipe
from . import environments as env
from .storage import encode, store


def claim(db, campaign, base, *, maintenance=False):
    """Serialize builds per campaign, merging independent queued additions."""
    with db.transaction():
        env.lock(db, campaign)
        db.execute(
            """UPDATE arc_environment SET state='failed',failure='timeout',updated=now()
               WHERE campaign=%s AND state IN ('resolving','building','verifying')
                 AND updated < now()-interval '15 minutes'""",
            (campaign,),
        )
        if (
            not maintenance
            and not db.execute(
                """SELECT 1 FROM arc_campaign WHERE name=%s AND desired='running'
               AND run_intent='running' AND approved IS NOT NULL AND NOT identity_hold""",
                (campaign,),
            ).fetchone()
        ):
            return None
        job = db.execute(
            """SELECT e.build,e.parent_epoch,p.base,p.requirements,p.inputs,p.candidate
               FROM arc_environment e JOIN arc_environment_plan p USING(campaign,build)
               WHERE e.campaign=%s AND e.state='requested' AND (NOT %s OR p.author IN ('controller','chat'))
               AND (p.author<>'chat' OR EXISTS (
                   SELECT 1 FROM arc_campaign c WHERE c.name=e.campaign
                   AND c.desired IN ('paused','running') AND NOT c.identity_hold))
               AND NOT EXISTS
               (SELECT FROM arc_environment WHERE campaign=%s
                AND state IN ('resolving','building','verifying'))
               ORDER BY p.created,e.build LIMIT 1""",
            (campaign, maintenance, campaign),
        ).fetchone()
        if not job:
            return None
        active = env.current(db, campaign)
        try:
            if base != job["base"]:
                raise ValueError("wrong launcher")
            if job["candidate"] and active["epoch"] != job["parent_epoch"]:
                raise ValueError("stale candidate")
            if active["epoch"] != job["parent_epoch"]:
                # Never reintroduce a tool deliberately removed by rollback or
                # overwrite a different version accepted by a concurrent job.
                if db.execute(
                    """SELECT 1 FROM arc_environment_activation a
                       JOIN arc_environment_activation b USING(campaign,build)
                       WHERE a.campaign=%s AND a.epoch>%s AND b.epoch<a.epoch""",
                    (campaign, job["parent_epoch"]),
                ).fetchone():
                    raise ValueError("rolled back")
                original = db.execute(
                    """SELECT inputs FROM arc_environment_activation
                       JOIN arc_environment_plan USING(campaign,build)
                       WHERE campaign=%s AND epoch=%s""",
                    (campaign, job["parent_epoch"]),
                ).fetchone()
                previous = (
                    {t["name"]: t for t in original["inputs"]} if original else {}
                )
                changed = {
                    t["name"]: t
                    for t in active["inputs"]
                    if previous.get(t["name"]) != t
                }
                for item in job["inputs"]:
                    if (
                        item["name"] in changed
                        and item != changed[item["name"]]
                        and env.inventory([item])[0] in job["requirements"]
                    ):
                        raise ValueError("conflicting tool versions")
            tools = env.resolve(db, active["inputs"], job["requirements"])
            key = recipe(base, [Tool(**tool) for tool in tools])
        except ValueError:
            env.advance(db, campaign, job["build"], "requested", failure="denied")
            return None
        lease = uuid4()
        build = job["build"]
        # Keep the original request identity and recipe immutable. The resolved
        # child of a newer activation is a distinct build.
        if job["parent_epoch"] != active["epoch"]:
            author = env.status(db, campaign, build)
            env.advance(db, campaign, build, "requested", failure="superseded")
            try:
                replacement = env.submit(
                    db,
                    campaign,
                    active["epoch"],
                    job["requirements"],
                    author["author"],
                    author["reason"],
                    base,
                )
            except ValueError:
                return None
            db.execute(
                "UPDATE arc_environment_plan SET replacement=%s WHERE campaign=%s AND build=%s",
                (replacement, campaign, build),
            )
            build = replacement
            if env.status(db, campaign, build)["state"] != "requested":
                return None
        if not db.execute(
            """UPDATE arc_environment_plan p SET lease=%s FROM arc_environment e
               WHERE p.campaign=%s AND p.build=%s AND p.inputs=%s
                 AND p.campaign=e.campaign AND p.build=e.build AND e.recipe=%s RETURNING p.build""",
            (lease, campaign, build, Jsonb(tools), key),
        ).fetchone():
            raise ValueError("build does not match catalog")
        env.advance(db, campaign, build, "requested")
        return dict(
            campaign=campaign,
            build=build,
            epoch=active["epoch"],
            base=base,
            lease=lease,
            recipe=key,
            inputs=tools,
        )


def transition(db, job, expected, *, failure=None, manifest=None, checks=None):
    c, build = job["campaign"], job["build"]
    with db.transaction():
        env.lock(db, c)
        bound = db.execute(
            """SELECT 1 FROM arc_environment_plan p JOIN arc_environment e USING(campaign,build)
               WHERE p.campaign=%s AND p.build=%s AND p.lease=%s AND e.recipe=%s
               AND e.parent_epoch=%s AND p.inputs=%s AND p.base=%s
               AND e.updated >= now()-interval '15 minutes'""",
            (
                c,
                build,
                job["lease"],
                job["recipe"],
                job["epoch"],
                Jsonb(job["inputs"]),
                job["base"],
            ),
        ).fetchone()
        if not bound:
            raise ValueError("environment claim mismatch")
        if failure or expected != "verifying":
            return env.advance(db, c, build, expected, failure=failure)
        if env.active(db, c)["epoch"] != job["epoch"]:
            return env.advance(db, c, build, expected, failure="denied")
        try:
            if env.resolve(db, [], env.inventory(job["inputs"])) != job["inputs"]:
                raise ValueError("catalog changed")
        except ValueError:
            return env.advance(db, c, build, expected, failure="denied")
        if checks != env.inventory(job["inputs"]):
            raise ValueError("incomplete verification")
        proof = store(
            db, encode(dict(recipe=job["recipe"], userspace=manifest, checks=checks))
        )
        env.advance(
            db,
            c,
            build,
            expected,
            evidence=dict(recipe=job["recipe"], userspace=manifest, proof=proof),
        )
        if not db.execute(
            "SELECT 1 FROM arc_environment_plan WHERE campaign=%s AND build=%s AND candidate IS NOT NULL",
            (c, build),
        ).fetchone():
            env.activate(db, c, job["epoch"], build)
        return "ready"
