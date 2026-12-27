"""Approved offline table transforms. No agent turns, secrets or network."""

import argparse
import base64
import json
import logging
import os
import re
import time
import uuid
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from . import peer_relay, products, repository, repository_tools
from .products import identifier, require
from .storage import connect, digest, encode, store

LOG = logging.getLogger(__name__)
ACTIVE = """c.desired='running' AND c.run_intent='running' AND NOT c.identity_hold
    AND c.approved IS NOT NULL AND c.blockers='[]' AND c.unknowns=c.waived_unknowns
    AND c.package=j.spec->>'package' AND c.repository=j.spec->>'repository'"""
QUOTA = 256 << 20


def migrate(db):
    db.execute("""
      CREATE TABLE IF NOT EXISTS arc_product_job(
        campaign text REFERENCES arc_campaign NOT NULL, name text NOT NULL,
        grant_id text NOT NULL, spec jsonb NOT NULL, script text NOT NULL,
        due timestamptz NOT NULL DEFAULT now(), last_event bigint NOT NULL,
        active uuid, disabled boolean NOT NULL DEFAULT false,
        PRIMARY KEY(campaign,name)
      );
      CREATE TABLE IF NOT EXISTS arc_product_run(
        id uuid PRIMARY KEY, campaign text NOT NULL, name text NOT NULL,
        grant_id text NOT NULL, event bigint NOT NULL, started timestamptz NOT NULL DEFAULT now(),
        finished timestamptz, state text NOT NULL, digest text REFERENCES arc_artifact,
        size integer, version integer, input_receipt text,
        FOREIGN KEY(campaign,name) REFERENCES arc_product_job
      );
      CREATE INDEX IF NOT EXISTS arc_active_product_runs ON arc_product_run(started) WHERE finished IS NULL;
      CREATE INDEX IF NOT EXISTS arc_product_history ON arc_product_run(campaign,name,started DESC);
    """)


def script_at(repo, package, name):
    path = ".arc/products/" + identifier(name) + ".py"
    repo.deadline = time.monotonic() + 10
    repository_tools.pin_tree(repo, package)
    entry = repo.git("ls-tree", "-z", package, "--", path)
    match = re.fullmatch(
        rb"100(?:644|755) blob ([0-9a-f]{40})\t" + re.escape(path.encode()) + b"\x00",
        entry,
    )
    require(match, "producer must be a regular file")
    oid = match[1].decode()
    repository_tools.fetch_blobs(repo, [oid])
    require(0 < int(repo.git("cat-file", "-s", oid)) <= repository_tools.MAX_TEXT)
    return repo.git("cat-file", "blob", oid).decode()


def register(db, campaign, spec, confirm=None):
    require(
        type(spec) is dict
        and spec.keys() - {"key"}
        == {"name", "input", "refresh", "columns", "schema_version"}
    )
    name = identifier(spec["name"])
    require(
        name != spec["input"]
        and spec["refresh"] in ("hourly", "daily", "after_evaluation")
    )
    source = products.describe(db, campaign, spec["input"])
    require("input" not in source and "snapshot" not in source, "only worker tables can be inputs")
    row = db.execute(
        "SELECT repository,package,github_project FROM arc_campaign WHERE name=%s",
        (campaign,),
    ).fetchone()
    with repository.open_repository(
        campaign, row["repository"], row["github_project"]
    ) as repo:
        script = script_at(repo, row["package"], name)
    policy = dict(
        name=name,
        campaign=campaign,
        stack=os.getenv("ARC_GIT_STACK", "owner"),
        repository=row["repository"],
        package=row["package"],
        script_digest=digest(script.encode()),
        input=source["name"],
        input_schema=source["schema_version"],
        refresh=spec["refresh"],
        **products.schema(spec),
    )
    grant = digest(encode(policy))
    if confirm is None:
        return {"review": grant, "policy": policy, "script": script}
    require(confirm == grant, "producer review changed")
    with db.transaction():
        products.lock(db, campaign, name)
        existing = latest(db, campaign, name)
        require(
            not existing
            or (existing["metadata"].get("input") and not existing["revoked"]),
            "choose a derived product name",
        )
        db.execute(
            """INSERT INTO arc_product_job(campaign,name,grant_id,spec,script,last_event)
            VALUES(%s,%s,%s,%s,%s,coalesce((SELECT max(id) FROM arc_node WHERE campaign=%s AND kind='evaluation'),0))
            ON CONFLICT(campaign,name) DO UPDATE SET grant_id=excluded.grant_id,spec=excluded.spec,
               script=excluded.script,last_event=excluded.last_event,due=now(),disabled=false
            WHERE arc_product_job.active IS NULL AND (arc_product_job.disabled OR arc_product_job.grant_id<>excluded.grant_id)""",
            (campaign, name, grant, Jsonb(policy), script, campaign),
        )
        require(
            db.execute(
                "SELECT 1 FROM arc_product_job WHERE campaign=%s AND name=%s AND grant_id=%s AND NOT disabled",
                (campaign, name, grant),
            ).fetchone(),
            "refresh in progress",
        )
    return {"name": name, "grant": grant}


def latest(db, campaign, name):
    return db.execute(
        """SELECT version,metadata,revoked FROM arc_product_version
        WHERE campaign=%s AND name=%s ORDER BY version DESC LIMIT 1""",
        (campaign, name),
    ).fetchone()


def status(db, campaign, name):
    return db.execute(
        f"""SELECT j.spec->>'refresh' AS schedule, j.disabled,
        ({ACTIVE}) AS runnable, r.state, r.started::text, r.finished::text, r.version
        FROM arc_product_job j JOIN arc_campaign c ON c.name=j.campaign
        LEFT JOIN LATERAL (SELECT * FROM arc_product_run WHERE campaign=j.campaign
            AND name=j.name ORDER BY started DESC LIMIT 1) r ON true
        WHERE j.campaign=%s AND j.name=%s""",
        (campaign, name),
    ).fetchone()


def claim(db):
    with db.transaction():
        # Recover interrupted leases without replaying the same scheduled event.
        db.execute("""WITH stale AS (
            UPDATE arc_product_run SET state='interrupted',finished=now()
            WHERE finished IS NULL AND started<now()-interval '2 minutes' RETURNING id)
            UPDATE arc_product_job SET active=NULL WHERE active IN (SELECT id FROM stale)""")
        job = db.execute(f"""SELECT j.*,c.intent_epoch,c.approved,event.id AS event
            FROM arc_product_job j JOIN arc_campaign c ON j.campaign=c.name
            LEFT JOIN LATERAL (SELECT id FROM arc_node WHERE campaign=j.campaign
               AND kind='evaluation' ORDER BY id DESC LIMIT 1) event ON true
            WHERE j.active IS NULL AND NOT j.disabled AND {ACTIVE} AND j.due<=now()
              AND (j.spec->>'refresh'<>'after_evaluation' OR event.id>j.last_event)
            ORDER BY j.due,j.campaign,j.name LIMIT 1 FOR UPDATE OF j SKIP LOCKED""").fetchone()
        if not job:
            return None
        job["id"] = uuid.uuid4()
        event = job["event"] or 0
        db.execute(
            """UPDATE arc_product_job SET active=%s,last_event=%s,
            due=now()+CASE spec->>'refresh' WHEN 'daily' THEN interval '1 day'
                 WHEN 'hourly' THEN interval '1 hour' ELSE interval '10 seconds' END
            WHERE campaign=%s AND name=%s""",
            (job["id"], event, job["campaign"], job["name"]),
        )
        db.execute(
            """INSERT INTO arc_product_run(id,campaign,name,grant_id,event,state)
            VALUES(%s,%s,%s,%s,%s,'running')""",
            (job["id"], job["campaign"], job["name"], job["grant_id"], event),
        )
        return job


def authorized(db, job, lock=False):
    return bool(
        db.execute(
            f"""SELECT 1 FROM arc_product_job j JOIN arc_campaign c ON c.name=j.campaign
        WHERE j.active=%s AND j.grant_id=%s AND NOT j.disabled AND {ACTIVE}
        AND c.intent_epoch=%s AND c.approved=%s"""
            + (" FOR SHARE OF c,j" if lock else ""),
            (job["id"], job["grant_id"], job["intent_epoch"], job["approved"]),
        ).fetchone()
    )


def finish(db, job, state, **result):
    with db.transaction():
        db.execute(
            """UPDATE arc_product_run SET finished=now(),state=%s,digest=%s,size=%s,version=%s,input_receipt=%s
            WHERE id=%s AND finished IS NULL""",
            (
                state,
                result.get("digest"),
                result.get("size"),
                result.get("version"),
                result.get("input_receipt"),
                job["id"],
            ),
        )
        db.execute(
            "UPDATE arc_product_job SET active=NULL WHERE active=%s", (job["id"],)
        )


def run(db, job, done):
    c, name, spec = job["campaign"], job["name"], job["spec"]

    def allowed():
        return not done.is_set() and authorized(db, job)

    stage = "input unavailable"
    try:
        require(allowed())
        source = products.describe(db, c, spec["input"])
        require(
            "input" not in source and source["schema_version"] == spec["input_schema"]
        )
        rows = products.load(db, c, source)
        stage = "producer unavailable"
        require(
            spec["stack"] == os.getenv("ARC_GIT_STACK", "owner")
            and digest(encode(spec)) == job["grant_id"]
        )
        require(digest(job["script"].encode()) == spec["script_digest"])
        packet = {
            "purpose": "product",
            "campaign": c,
            "image": os.environ["ARC_SUBSCRIPTION_IMAGE"],
            "producer": job["script"],
            "input": encode(rows).decode(),
        }
        reply = peer_relay.exchange(packet, allowed)
        if not allowed():
            stage = "approval or input changed"
            raise ValueError(stage)
        require(set(reply) == {"prepared"})
        stage = "invalid output"
        raw = base64.b64decode(reply["prepared"], validate=True)
        output = products.table(raw, spec)
        sha = digest(raw)
        stage = "approval or input changed"
        with db.transaction():
            db.execute("SET LOCAL lock_timeout='2s'")
            require(not done.is_set() and authorized(db, job, lock=True))
            for key in sorted((name, source["name"])):
                products.lock(db, c, key)
            require(
                products.describe(db, c, spec["input"])["receipt"] == source["receipt"]
            )
            old = latest(db, c, name)
            require(not old or (old["metadata"].get("input") and not old["revoked"]))
            expected = old["version"] if old else 0
            if (
                old
                and old["metadata"]["digest"] == sha
                and old["metadata"]["grant"] == job["grant_id"]
                and old["metadata"]["input"]["receipt"] == source["receipt"]
            ):
                finish(
                    db,
                    job,
                    "unchanged",
                    version=expected,
                    input_receipt=source["receipt"],
                )
                return
            stage = "storage quota exceeded"
            db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 23))", (c,))
            used = db.execute(
                "SELECT coalesce(sum(size),0) AS bytes FROM arc_product_run WHERE campaign=%s",
                (c,),
            ).fetchone()["bytes"]
            require(used + len(raw) <= QUOTA)
            stage = "publication failed"
            store(db, raw, sha)
            contract = products.schema(spec)
            meta = dict(
                **contract,
                producer="project",
                publisher="scheduler",
                project_revision=spec["package"],
                report=source["report"],
                investigation=source["investigation"],
                output_id=source["output_id"],
                digest=sha,
                row_count=len(output),
                run=str(job["id"]),
                grant=job["grant_id"],
                input={k: source[k] for k in ("name", "version", "receipt", "digest")},
            )
            packet = dict(campaign=c, name=name, version=expected + 1, **meta)
            products.commit(
                db, c, name, expected, contract, meta, packet, digest(encode(packet))
            )
            finish(
                db,
                job,
                "published",
                version=expected + 1,
                digest=sha,
                size=len(raw),
                input_receipt=source["receipt"],
            )
    except (ValueError, TypeError, KeyError, OSError, psycopg.Error):
        LOG.warning("Product refresh %s failed at %s", job["id"], stage)
        finish(db, job, stage)


def worker(done):
    while not done.wait(5):
        try:
            with connect() as db:
                job = claim(db)
                if job:
                    run(db, job, done)
        except Exception as exc:  # noqa: BLE001 - keep the scheduler alive, stale leases are recovered
            LOG.warning("Product scheduler unavailable (%s)", type(exc).__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign")
    parser.add_argument("manifest", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--confirm")
    group.add_argument("--disable")
    args = parser.parse_args()
    spec = products.parse(args.manifest.read_bytes())
    with connect() as db:
        if args.disable:
            require(
                db.execute(
                    "UPDATE arc_product_job SET disabled=true WHERE campaign=%s AND name=%s AND grant_id=%s",
                    (args.campaign, spec["name"], args.disable),
                ).rowcount,
                "unknown grant",
            )
        else:
            print(json.dumps(register(db, args.campaign, spec, args.confirm), indent=2))


if __name__ == "__main__":
    main()
