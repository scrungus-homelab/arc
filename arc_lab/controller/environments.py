"""Campaign-scoped environment generations. No build commands or network access."""

import re
from uuid import uuid4

from psycopg.types.json import Jsonb


NEXT = {
    "requested": "resolving",
    "resolving": "building",
    "building": "verifying",
    "verifying": "ready",
}
FAILURES = {
    "loopback",
    "superseded",
    "fetch",
    "timeout",
    "integrity",
    "denied",
    "unsupported",
    "verification",
}


def active(db, campaign):
    row = db.execute(
        """SELECT epoch,build,result FROM arc_environment_activation
           JOIN arc_environment USING(campaign,build) WHERE campaign=%s
           ORDER BY epoch DESC LIMIT 1""",
        (campaign,),
    ).fetchone()
    return row or dict(epoch=0, build=None, result=None)


def lock(db, campaign):
    if not db.execute(
        "SELECT 1 FROM arc_campaign WHERE name=%s FOR NO KEY UPDATE", (campaign,)
    ).fetchone():
        raise ValueError("unknown campaign")


def request(db, campaign, request_id, epoch, recipe):
    """Accept a resolved immutable recipe. Caller derives campaign from the active grant."""
    if type(epoch) is not int or epoch < 0 or not re.fullmatch("[a-f0-9]{64}", recipe):
        raise ValueError("invalid environment request")
    with db.transaction():
        lock(db, campaign)
        prior = db.execute(
            """SELECT build,recipe,parent_epoch FROM arc_environment_request
               JOIN arc_environment USING(campaign,build) WHERE campaign=%s AND request=%s""",
            (campaign, request_id),
        ).fetchone()
        if prior:
            if (prior["recipe"], prior["parent_epoch"]) != (recipe, epoch):
                raise ValueError("request already bound")
            return prior["build"]
        if active(db, campaign)["epoch"] != epoch:
            raise ValueError("inspect the active generation before requesting tools")
        matching = db.execute(
            """SELECT build FROM arc_environment WHERE campaign=%s AND parent_epoch=%s
               AND recipe=%s AND state <> 'failed'""",
            (campaign, epoch, recipe),
        ).fetchone()
        if matching:
            build = matching["build"]
        else:
            build = uuid4()
            db.execute(
                """INSERT INTO arc_environment(campaign,build,parent_epoch,recipe,state)
                   VALUES (%s,%s,%s,%s,'requested')""",
                (campaign, build, epoch, recipe),
            )
        db.execute(
            "INSERT INTO arc_environment_request VALUES (%s,%s,%s)",
            (campaign, request_id, build),
        )
        return build


def advance(db, campaign, build, expected, *, evidence=None, failure=None):
    """Trusted verifier only. Seal one transition, checking the stage under lock."""
    if expected not in NEXT or (failure is not None and failure not in FAILURES):
        raise ValueError("invalid environment transition")
    state = "failed" if failure else NEXT[expected]
    if state == "ready":
        if (
            not isinstance(evidence, dict)
            or set(evidence) != {"recipe", "userspace", "proof"}
            or not all(
                isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)
                for v in evidence.values()
            )
        ):
            raise ValueError("invalid environment evidence")
    elif evidence is not None:
        raise ValueError("unexpected evidence")
    with db.transaction():
        lock(db, campaign)
        row = db.execute(
            """UPDATE arc_environment SET state=%s,result=%s,failure=%s,updated=now()
               WHERE campaign=%s AND build=%s AND state=%s AND recipe=coalesce(%s,recipe)
               RETURNING state""",
            (
                state,
                Jsonb(evidence) if evidence else None,
                failure,
                campaign,
                build,
                expected,
                evidence["recipe"] if evidence else None,
            ),
        ).fetchone()
        if not row:
            raise ValueError("build stage or recipe changed")
        return state


def activate(db, campaign, epoch, build, *, rollback=False):
    """Append an activation under the same lock as research scheduling."""
    with db.transaction():
        lock(db, campaign)
        current = active(db, campaign)
        if current["epoch"] != epoch:
            raise ValueError("active generation changed")
        if current["build"] == build:
            return current
        row = db.execute(
            """SELECT parent_epoch FROM arc_environment WHERE campaign=%s AND build=%s AND state='ready'""",
            (campaign, build),
        ).fetchone()
        if not row:
            raise ValueError("verified environment required")
        if db.execute(
            """SELECT 1 FROM arc_review r JOIN arc_work w USING(operation)
            JOIN arc_environment_plan p ON p.operation=r.operation WHERE w.campaign=%s AND p.build<>%s
            AND r.publishing AND w.state NOT IN ('finished','failed')""",
            (campaign, build),
        ).fetchone():
            raise ValueError("wait for candidate publication")
        if rollback:
            if not db.execute(
                "SELECT 1 FROM arc_environment_activation WHERE campaign=%s AND build=%s",
                (campaign, build),
            ).fetchone():
                raise ValueError("rollback requires a previously active generation")
        elif row["parent_epoch"] != epoch:
            raise ValueError("rebuild against the current generation")
        db.execute(
            "INSERT INTO arc_environment_activation(campaign,epoch,build) VALUES (%s,%s,%s)",
            (campaign, epoch + 1, build),
        )
        return active(db, campaign)


def migrate(db):
    # Catalog inputs come only from trusted provisioning, never agent-supplied URLs.
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS arc_environment_tool (
            tool text PRIMARY KEY, descriptor jsonb NOT NULL, enabled boolean NOT NULL DEFAULT true
        );
        CREATE TABLE IF NOT EXISTS arc_environment_plan (
            campaign text NOT NULL, build uuid NOT NULL, base text NOT NULL,
            inputs jsonb NOT NULL, requirements jsonb NOT NULL, inventory jsonb NOT NULL,
            author text NOT NULL, reason text NOT NULL, lease uuid, replacement uuid, created timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (campaign,build),
            FOREIGN KEY (campaign,build) REFERENCES arc_environment
        );
        ALTER TABLE arc_environment_plan ADD COLUMN IF NOT EXISTS candidate text;
        ALTER TABLE arc_environment_plan ADD COLUMN IF NOT EXISTS operation uuid;
        CREATE UNIQUE INDEX IF NOT EXISTS arc_environment_candidate ON arc_environment_plan(operation) WHERE operation IS NOT NULL;
        CREATE TABLE IF NOT EXISTS arc_environment_grant (
            job text PRIMARY KEY, binding text NOT NULL, updated timestamptz NOT NULL DEFAULT now()
        );
        CREATE OR REPLACE VIEW arc_environment_current AS
            SELECT DISTINCT ON (a.campaign) a.campaign,a.epoch,a.build,p.inventory,p.base,
                e.result->>'userspace' AS userspace,p.author,p.reason,p.inputs
            FROM arc_environment_activation a JOIN arc_environment e USING(campaign,build)
            LEFT JOIN arc_environment_plan p USING(campaign,build)
            ORDER BY a.campaign,a.epoch DESC;
        ALTER TABLE arc_frontier ADD COLUMN IF NOT EXISTS environment_requirements jsonb NOT NULL DEFAULT '[]';
        ALTER TABLE arc_frontier ADD COLUMN IF NOT EXISTS environment_checkpoint text REFERENCES arc_artifact;
        ALTER TABLE arc_frontier ADD COLUMN IF NOT EXISTS environment_build uuid;
        CREATE INDEX IF NOT EXISTS arc_environment_pending ON arc_environment(campaign, updated)
            WHERE state NOT IN ('ready','failed');
    """
    )


def register(db, base, tool):
    """Only register a verified archive from the operator's content store."""
    from dataclasses import asdict
    from ..environment_recipe import recipe

    recipe(base, [tool])
    key = tool.name + "@" + tool.version
    if not db.execute(
        """INSERT INTO arc_environment_tool VALUES (%s,%s,true)
           ON CONFLICT(tool) DO UPDATE SET enabled=true
           WHERE arc_environment_tool.descriptor=excluded.descriptor RETURNING tool""",
        (key, Jsonb(asdict(tool))),
    ).fetchone():
        raise ValueError("tool version already bound to different bytes")
    return key


def current(db, campaign):
    row = db.execute(
        "SELECT * FROM arc_environment_current WHERE campaign=%s", (campaign,)
    ).fetchone()
    if row:
        from ..environment_recipe import Tool, recipe
        from .storage import digest, encode

        if not row["base"] or inventory(row["inputs"]) != row["inventory"]:
            raise ValueError("missing verified campaign environment plan")
        identity = recipe(row["base"], [Tool(**tool) for tool in row["inputs"]])
        proof = encode(
            dict(recipe=identity, userspace=row["userspace"], checks=row["inventory"])
        )
        if not db.execute(
            """SELECT 1 FROM arc_environment e JOIN arc_artifact a
             ON a.digest=e.result->>'proof' WHERE e.campaign=%s AND e.build=%s
             AND e.state='ready' AND e.recipe=%s AND a.digest=%s AND a.data=%s""",
            (campaign, row["build"], identity, digest(proof), proof),
        ).fetchone():
            raise ValueError("environment verification failed")
    return row or dict(epoch=0, inventory=[], inputs=[], build=None)


def inventory(tools):
    return sorted(t["name"] + "@" + t["version"] for t in tools)


class ToolRequestError(ValueError):
    """Safe explanation for the requesting agent."""


def resolve(db, active_inputs, requirements):
    from ..environment_recipe import package
    from dataclasses import asdict

    if not requirements or len(requirements) > 8:
        raise ValueError("expected 1 to 8 catalog entries")
    rows = db.execute(
        "SELECT descriptor FROM arc_environment_tool WHERE enabled AND tool=ANY(%s)",
        (requirements,),
    ).fetchall()
    added = {r["descriptor"]["name"]: r["descriptor"] for r in rows}
    for key in requirements:
        if item := package(key):
            added[item.name] = asdict(item)
    if len(added) != len(requirements):
        raise ToolRequestError(
            "Unknown or duplicate tool. Use an exact environment.search entry or a pinned "
            "pip-name@version or npm-name@version. Python packages require pypi.org and "
            "files.pythonhosted.org in Allowed HTTPS hosts."
        )
    merged = {t["name"]: t for t in active_inputs}
    merged.update(added)
    tools = [merged[k] for k in sorted(merged)]
    fixed = [k for k in inventory(tools) if not package(k)]
    if len(tools) > 8 or db.execute(
        "SELECT count(*) AS n FROM arc_environment_tool WHERE enabled AND tool=ANY(%s)",
        (fixed,),
    ).fetchone()["n"] != len(fixed):
        raise ValueError("unsupported or disabled environment")
    return tools


def submit(
    db,
    campaign,
    epoch,
    requirements,
    author,
    reason,
    base,
    *,
    candidate=None,
    operation=None,
):
    """Caller holds the campaign lock. A request never changes the active pointer."""
    from ..environment_recipe import Tool, recipe

    with db.transaction():
        lock(db, campaign)
        prior = current(db, campaign)
        if prior["epoch"] != epoch:
            raise ToolRequestError("Call environment.inspect and use the current epoch.")
        tools = resolve(db, prior["inputs"], requirements)
        from ..environment_recipe import package_hosts

        needed = package_hosts(tools)
        if needed and not needed.issubset(
            db.execute(
                "SELECT external_hosts FROM arc_campaign WHERE name=%s", (campaign,)
            ).fetchone()["external_hosts"]
        ):
            raise ToolRequestError(
                "Review Allowed HTTPS hosts for " + ", ".join(sorted(needed))
            )
        names = {t["name"] for t in tools}
        if ("python-deps" in names and any(n.startswith("pip-") for n in names)) or (
            "node-deps" in names and any(n.startswith("npm-") for n in names)
        ):
            raise ValueError("Package conflicts with the installed project lock")
        if "cargo-deps" in names and "rust" not in names:
            raise ValueError("cargo-deps requires a catalog Rust runtime")
        if "node-deps" in names and "node" not in names:
            raise ValueError("node-deps requires a catalog Node runtime")
        key = recipe(base, [Tool(**item) for item in tools])
        if prior.get("base") == base and prior["inputs"] == tools:
            return prior["build"]
        if (
            db.execute(
                """SELECT count(*) AS n FROM arc_environment WHERE campaign=%s
               AND recipe=%s AND parent_epoch=%s AND state='failed'
               AND updated > now()-interval '1 hour'""",
                (campaign, key, epoch),
            ).fetchone()["n"]
            >= 3
        ):
            raise ValueError("retry limit reached for this recipe")
        if (
            db.execute(
                """SELECT count(*) AS n FROM arc_environment WHERE campaign=%s
               AND state NOT IN ('failed','ready') AND recipe<>%s""",
                (campaign, key),
            ).fetchone()["n"]
            >= 8
        ):
            raise ValueError("too many pending builds")
        build = request(db, campaign, uuid4(), epoch, key)
        db.execute(
            """INSERT INTO arc_environment_plan
               (campaign,build,base,inputs,requirements,inventory,author,reason,candidate,operation)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (
                campaign,
                build,
                base,
                Jsonb(tools),
                Jsonb(sorted(requirements)),
                Jsonb(inventory(tools)),
                author,
                reason[:300],
                candidate,
                operation,
            ),
        )
        owner = db.execute(
            "SELECT operation,candidate FROM arc_environment_plan WHERE campaign=%s AND build=%s",
            (campaign, build),
        ).fetchone()
        if (owner["operation"], owner["candidate"]) != (operation, candidate):
            raise ValueError("Build is already bound to a different scope")
        return build


REMEDIES = {
    "loopback": "The Codex sandbox blocks local previews. Use offline checks until loopback is available.",
    "fetch": "Restore the approved input and retry.",
    "timeout": "Retry when build capacity is available.",
    "integrity": "Check the approved archive digest and format.",
    "denied": "Inspect the current generation and resolve conflicting requirements.",
    "unsupported": "Choose tools available for the current platform.",
    "verification": "Correct the failed tool or lock before requesting another build.",
    "superseded": "Follow the replacement build.",
}


def status(db, campaign, build):
    if not re.fullmatch("[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", str(build)):
        raise ValueError("invalid build")
    row = db.execute(
        """SELECT e.build::text,e.state,e.failure,e.parent_epoch,p.requirements,
                  p.author,p.reason,p.replacement::text,coalesce(c.build=e.build,false) AS active
           FROM arc_environment e JOIN arc_environment_plan p USING(campaign,build)
           LEFT JOIN arc_environment_current c ON c.campaign=e.campaign
           WHERE e.campaign=%s AND e.build=%s""",
        (campaign, build),
    ).fetchone()
    if not row:
        raise ValueError("unknown build")
    if row["failure"]:
        row["remedy"] = REMEDIES[row["failure"]]
    return row


def read(db, campaign, name, args):
    if name == "environment.search":
        sources = db.execute(
            """SELECT tool,descriptor->>'sha256' AS sha256,descriptor->'size' AS bytes
               FROM arc_environment_tool WHERE enabled AND
               strpos(lower(tool),lower(%s))>0 ORDER BY tool LIMIT 32""",
            (args.get("query", ""),),
        ).fetchall()
        return dict(tools=[row["tool"] for row in sources], sources=sources)
    if name == "environment.status":
        return status(db, campaign, args["build"])
    generation = current(db, campaign)
    rows = db.execute(
        """SELECT build::text,state,failure,requirements
           FROM arc_environment JOIN arc_environment_plan USING(campaign,build)
           WHERE campaign=%s ORDER BY updated DESC LIMIT 8""",
        (campaign,),
    ).fetchall()
    return dict(
        epoch=generation["epoch"],
        inventory=generation["inventory"],
        userspace=generation.get("userspace"),
        builds=rows,
    )


def discover(db, campaign, profile, args):
    from .mcp import registry

    if profile == "chat_draft":
        return registry.discover(profile, args)
    installed = set(current(db, campaign)["inventory"])
    packages = []
    for name in read(db, campaign, "environment.search", args)["tools"]:
        if name in installed:
            availability, action = (
                "installed",
                "Available to the next research operation.",
            )
        elif profile == "chat":
            availability, action = (
                "restricted",
                "A research agent can request this package.",
            )
        else:
            availability, action = (
                "provisionable",
                "Use environment.request with this exact entry.",
            )
        packages.append(dict(name=name, availability=availability, action=action))
    return registry.discover(profile, args, packages)


def write(db, turn, name, args):
    c = turn["campaign"]
    if name == "environment.retry":
        failed = status(db, c, args["build"])
        if failed["failure"] not in ("fetch", "timeout"):
            raise ValueError("correct the inputs before resubmitting")
        tools = failed["requirements"]
    else:
        tools = args["requirements"]
    spec = turn["spec"]
    author = "analist" if spec.get("methodology") == "analist" else turn["role"]
    build = submit(
        db, c, args["epoch"], tools, author, args["reason"], spec["live"]["image"]
    )
    return status(db, c, build)


def ensure_base(db, campaign, base):
    """Hold admission across launcher changes. Enqueue one rebuild per parent."""
    try:
        previous = current(db, campaign)
        if not previous["epoch"] or previous["base"] == base:
            return True
        if not db.execute(
            """SELECT 1 FROM arc_environment e JOIN arc_environment_plan p USING(campaign,build)
               WHERE e.campaign=%s AND e.parent_epoch=%s AND p.base=%s
               AND p.inputs=%s""",
            (campaign, previous["epoch"], base, Jsonb(previous["inputs"])),
        ).fetchone():
            submit(
                db,
                campaign,
                previous["epoch"],
                previous["inventory"],
                "controller",
                "Verify installed tools on the current ARC release",
                base,
            )
    except ValueError:
        # A disabled input or missing plan must never fall back to the default
        # image, or prevent other campaigns from being scheduled.
        return False
    return False


def pin(db, campaign, base, lane):
    """Called under the reservation lock. Keep the approved launcher separate."""
    generation = current(db, campaign)
    prior = db.execute(
        """SELECT spec->'environment' AS previous FROM arc_work
           WHERE campaign=%s AND spec->'environment'->>'role'=%s AND spec ? 'environment'
           AND EXISTS (SELECT FROM arc_turn t WHERE t.operation=arc_work.operation AND t.state='finished')
           ORDER BY created DESC LIMIT 1""",
        (campaign, lane),
    ).fetchone()
    before = prior["previous"]["inventory"] if prior else []
    if not generation["epoch"]:
        return dict(epoch=0, inventory=[], role=lane)
    if generation["base"] != base:
        raise ValueError("environment requires a rebuild for this ARC release")
    tools = generation["inventory"]
    rolled_back = db.execute(
        """SELECT 1 FROM arc_environment_activation WHERE campaign=%s
                          AND build=%s AND epoch<%s""",
        (campaign, generation["build"], generation["epoch"]),
    ).fetchone()
    return dict(
        role=lane,
        verified=True,
        rollback=bool(rolled_back),
        epoch=generation["epoch"],
        build=str(generation["build"]),
        userspace=generation["userspace"],
        inventory=tools,
        author=generation["author"],
        reason=generation["reason"],
        added=sorted(set(tools) - set(before)),
        removed=sorted(set(before) - set(tools)),
    )


def image_for(spec):
    """Look up the sealed reservation, never the latest active pointer at dispatch."""
    base = spec["live"]["image"]
    env = spec.get("environment", {})
    if not env.get("epoch"):
        return base
    if not re.fullmatch("[a-f0-9]{64}", env["userspace"]):
        raise ValueError("unverified environment digest")
    return base.split("@")[0] + "@sha256:" + env["userspace"]


def dashboard(db):
    """Bounded per-campaign summary. Never return inputs, secrets or full receipts."""
    from .scheduling import ENV_READY

    rows = db.execute(
        f"""
        WITH recent AS (
            SELECT campaign,e.state,e.failure,p.requirements,e.build::text,e.parent_epoch,p.base,
                   row_number() OVER(PARTITION BY campaign ORDER BY
                        e.state IN ('failed','ready'),e.updated DESC,e.build) AS position
            FROM arc_environment e JOIN arc_environment_plan p USING(campaign,build)
            WHERE e.failure IS DISTINCT FROM 'superseded'
        ), waiting AS (
            SELECT f.campaign,count(*) AS total FROM arc_frontier f
            WHERE f.status='queued' AND NOT {ENV_READY} GROUP BY f.campaign
        )
        SELECT r.campaign,coalesce(c.epoch,0) AS epoch,coalesce(c.inventory,'[]') AS inventory,
               coalesce(w.total,0) AS waiting,r.state,r.requirements,r.failure,r.build,r.parent_epoch,
               (SELECT max(a.epoch) FROM arc_environment_activation a
                 WHERE a.campaign=r.campaign AND a.build=r.build::uuid AND a.epoch<c.epoch
                 AND r.build<>c.build::text AND r.base=c.base) AS previous
        FROM recent r LEFT JOIN arc_environment_current c USING(campaign)
        LEFT JOIN waiting w USING(campaign)
        WHERE r.position<=8 ORDER BY r.campaign,r.position
    """
    )
    summaries = {}
    for row in rows:
        entry = summaries.setdefault(
            row["campaign"],
            dict(
                epoch=row["epoch"],
                inventory=row["inventory"],
                waiting=row["waiting"],
                builds=[],
            ),
        )
        build = dict(
            state=row["state"], requirements=row["requirements"], id=row["build"]
        )
        if row["previous"]:
            build["previous"] = row["previous"]
        if (
            row["failure"] in ("fetch", "timeout")
            and row["parent_epoch"] == row["epoch"]
        ):
            build["retry"] = True
        if row["failure"]:
            build["remedy"] = REMEDIES.get(row["failure"], "Review the failed build.")
        entry["builds"].append(build)
    return summaries


def operator(db, campaign, data, base):
    """Use the campaign lock and audited control request. Never change run intent."""
    generation = current(db, campaign)
    if generation["epoch"] != data["epoch"] or not base:
        raise ValueError("Environment changed. Review the current generation.")
    build = data["build"]
    info = status(db, campaign, build)
    if data["action"] == "retry-environment":
        if (
            info["failure"] not in ("fetch", "timeout")
            or info["parent_epoch"] != generation["epoch"]
        ):
            raise ValueError("Review the failed requirements before retrying.")
        target = submit(
            db,
            campaign,
            generation["epoch"],
            info["requirements"],
            "controller",
            "Operator retry",
            base,
        )
        return {"build": str(target)}
    prior = db.execute(
        """SELECT p.inputs FROM arc_environment_plan p JOIN arc_environment_activation a USING(campaign,build)
        WHERE p.campaign=%s AND p.base=%s AND p.build=%s AND a.epoch<%s LIMIT 1""",
        (campaign, base, build, generation["epoch"]),
    ).fetchone()
    if (
        not prior
        or info["active"]
        or resolve(db, [], inventory(prior["inputs"])) != prior["inputs"]
    ):
        raise ValueError("That generation is no longer eligible.")
    if db.execute(
        """SELECT 1 FROM arc_environment WHERE campaign=%s AND state NOT IN ('ready','failed')""",
        (campaign,),
    ).fetchone():
        raise ValueError("Wait for pending changes to finish first.")
    activate(db, campaign, generation["epoch"], build, rollback=True)
    result = current(db, campaign)
    return {"build": str(result["build"]), "epoch": result["epoch"]}
