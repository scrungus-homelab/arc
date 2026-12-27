import hashlib
import json
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def connect():
    return psycopg.connect(autocommit=True, row_factory=dict_row, connect_timeout=5)


def baseline(db):
    # This is the last cumulative, pre-ledger schema. Freeze it for upgrades.
    db.execute(Path(__file__).with_name("schema.sql").read_text())
    from .saved_plan import reconcile_conclusions

    reconcile_conclusions(db)


def chat_receipts(db):
    db.execute("""ALTER TABLE arc_message ADD COLUMN receipt_checked_at timestamptz,
        ADD COLUMN unverified_delivery jsonb;
        UPDATE arc_message SET answer=NULL
        WHERE state='unknown' AND answer='Chat usage unresolved. Research is independent.';
        CREATE INDEX arc_missing_chat_receipts ON arc_message(ordinal)
        WHERE state='unknown' AND receipt_checked_at IS NULL""")


def chat_failures(db):
    db.execute("ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS failure text")


def campaign_briefings(db):
    from . import briefing

    briefing.migrate(db)


def model_efforts(db):
    db.execute("ALTER TABLE arc_catalog ADD COLUMN IF NOT EXISTS efforts jsonb")


def campaign_environments(db):
    from . import environments

    environments.migrate(db)


def standard_policy(db):
    # Do not silently extend pre-standard approvals to new measurement tools.
    # Paused campaigns stay paused. Preserve all issued specs and receipts.
    db.execute(
        """UPDATE arc_campaign SET evaluator_grant=evaluator_grant-'overlap_evaluation'
                  WHERE evaluator_grant ? 'overlap_evaluation'"""
    )
    db.execute(
        """UPDATE arc_campaign SET desired=CASE WHEN desired='running' THEN 'paused' ELSE desired END,
                  run_intent=CASE WHEN run_intent='running' THEN 'paused' ELSE run_intent END,
                  activity=CASE WHEN desired='running' OR activity='queued' THEN 'paused' ELSE activity END,
                  approved=NULL,approval_binding=NULL,revision=revision+1,updated=now()
                  WHERE mode='subscription' AND approved IS NOT NULL"""
    )


def campaign_goals(db):
    from . import agenda

    agenda.migrate(db)


def retired_importer(db):
    # Version 9 was deployed. Keep its slot so later migrations cannot reuse it.
    pass


def remove_empty_import_queue(db):
    db.execute("""
        DO $$
        BEGIN
            IF to_regclass('arc_dataset_job') IS NOT NULL THEN
                LOCK TABLE arc_dataset_job IN ACCESS EXCLUSIVE MODE;
                IF NOT EXISTS (SELECT FROM arc_dataset_job) THEN
                    DROP TABLE arc_dataset_job;
                END IF;
            END IF;
        END $$""")


def chat_uploads(db):
    db.execute("""ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS reply_to jsonb,
        ADD COLUMN IF NOT EXISTS attachments jsonb NOT NULL DEFAULT '[]';
        CREATE TABLE IF NOT EXISTS arc_chat_file (
            request uuid NOT NULL REFERENCES arc_message(request) ON DELETE CASCADE,
            position integer NOT NULL,
            content bytea NOT NULL,
            PRIMARY KEY(request,position)
        )""")


def campaign_products(db):
    from . import products

    products.migrate(db)


def product_permissions(db):
    from . import products

    products.migrate_permissions(db)


def product_refreshes(db):
    from . import product_jobs

    product_jobs.migrate(db)


def product_snapshots(db):
    from . import product_snapshots as snapshots

    snapshots.migrate(db)


def evaluator_proposals(db):
    """Retain prior structured work once. Future chat text never creates proposals."""
    import re
    from .authoring import validate
    from .products import unique

    db.execute("ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS proposal jsonb")
    # Keep previously suppressed mission suggestions inert. The original
    # reply stays in the transcript.
    db.execute("""UPDATE arc_message m SET suggestion=NULL
        WHERE m.review IS NULL AND m.suggestion->'payload'->>'kind'='mission'
        AND (SELECT p.kind='evaluator' AND p.answer LIKE 'Question:%'
             FROM arc_message p WHERE p.thread=m.thread AND p.ordinal<m.ordinal
             AND p.state='answered' ORDER BY p.ordinal DESC LIMIT 1)""")
    db.execute("""UPDATE arc_message SET proposal=jsonb_build_object('mission', answer)
        WHERE proposal IS NULL AND kind='objective' AND state='answered' AND length(trim(answer)) BETWEEN 1 AND 2000
        AND ltrim(answer) NOT LIKE 'Question:%'""")
    db.execute("""UPDATE arc_message m SET review=NULL WHERE kind='evaluator'
        AND review='accepted' AND NOT EXISTS (SELECT 1 FROM arc_audit a
            WHERE a.request='install:'||m.request::text)""")
    for m in db.execute("""SELECT request,answer FROM arc_message
            WHERE proposal IS NULL AND kind='evaluator' AND state='answered' AND answer IS NOT NULL"""):
        text = m["answer"]
        try:
            if "```arc-evaluator" in text:
                (spec,) = re.findall(
                    r"^```arc-evaluator\n(.*?)\n```[ \t]*$", text, re.S | re.M
                )
                (source,) = re.findall(
                    r"^```python\n(.*?)\n```[ \t]*$", text, re.S | re.M
                )
                if text.count("```") != 4:
                    continue
                value = {
                    "program": dict(
                        json.loads(spec, object_pairs_hook=unique), source=source
                    )
                }
            else:
                rules = re.search(r"```json\s*(\[.*?\])\s*```", text, re.S)
                if not rules:
                    continue
                value = {"checks": json.loads(rules[1])}
            validate(value)
            if "\\u0000" in encode(value).decode():
                continue
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            RecursionError,
            OverflowError,
        ):
            continue
        db.execute(
            "UPDATE arc_message SET proposal=%s WHERE request=%s",
            (Jsonb(value), m["request"]),
        )


MIGRATIONS = (
    baseline,
    chat_receipts,
    chat_failures,
    campaign_briefings,
    model_efforts,
    campaign_environments,
    standard_policy,
    campaign_goals,
    retired_importer,
    remove_empty_import_queue,
    chat_uploads,
    campaign_products,
    product_permissions,
    product_refreshes,
    product_snapshots,
    evaluator_proposals,
)


def migrate(db):
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(12401653)")
        if not db.execute(
            "SELECT to_regclass('arc_schema_migration') AS ledger"
        ).fetchone()["ledger"]:
            db.execute("""CREATE TABLE arc_schema_migration(
                version int PRIMARY KEY, applied timestamptz NOT NULL DEFAULT now())""")
        applied = [
            r["version"]
            for r in db.execute(
                "SELECT version FROM arc_schema_migration ORDER BY version"
            )
        ]
        if applied != list(range(1, len(applied) + 1)) or len(applied) > len(
            MIGRATIONS
        ):
            raise ValueError("unsupported controller migrations")
        for number, apply in enumerate(MIGRATIONS, 1):
            if number > len(applied):
                apply(db)
                db.execute(
                    "INSERT INTO arc_schema_migration(version) VALUES(%s)", (number,)
                )
        # Compatibility checks are ongoing safety checks, even on a current database.
        if db.execute(
            """SELECT 1 FROM arc_work WHERE spec ? 'live'
                AND (lane NOT IN ('mastermind','worker','analist','grade')
                    OR spec#>>'{live,transport}' IS DISTINCT FROM 'mounted-v1'
                    OR spec->>'director_version' IS DISTINCT FROM
                    (CASE WHEN spec ? 'promotion' THEN '3'
                          ELSE '7' END)
                    OR (NOT (spec ? 'promotion') AND spec->>'coordination' IS DISTINCT FROM 'mcp-v1'))
                AND state IN ('reserved','dispatching','submitted','unknown') LIMIT 1"""
        ).fetchone():
            raise ValueError("drain legacy subscription work before migrating")
        if db.execute("SELECT version FROM arc_version").fetchone()["version"] != 1:
            raise ValueError("unsupported controller schema")


def lock_owner(db, operation):
    """Serialize a campaign transition before taking any of its work locks."""
    return db.execute(
        """SELECT c.* FROM arc_campaign c JOIN arc_work w ON c.name=w.campaign
           WHERE w.operation=%s FOR NO KEY UPDATE OF c""",
        (operation,),
    ).fetchone()


def retry_conflicts(operation):
    """Replay only aborted, database-only units. Never retry ambiguous commits."""
    import time

    for attempt in range(4):
        try:
            return operation()
        except (
            psycopg.errors.DeadlockDetected,
            psycopg.errors.SerializationFailure,
            psycopg.errors.LockNotAvailable,
        ):
            if attempt == 3:
                raise
            time.sleep(0.025 * 2**attempt)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def store(db, data, expected=None):
    key = digest(data)
    if expected is not None and key != expected:
        raise ValueError("artifact digest mismatch")
    db.execute(
        "INSERT INTO arc_artifact VALUES (%s,%s) ON CONFLICT DO NOTHING", (key, data)
    )
    return key


def audit(db, request, name, action, source, reason, changes):
    db.execute(
        """INSERT INTO arc_audit(request,campaign,action,source,reason,changes)
                  VALUES (%s,%s,%s,%s,%s,%s)""",
        (request, name, action, source, reason, Jsonb(changes)),
    )


def approval_digest(policy):
    """Bind campaign authority independently of the fleet subscription release.

    Keep the full immutable image in each operation and job receipt. Evaluator
    identity, including any custom grader, remains part of the approval.
    """
    return digest(encode({k: v for k, v in policy.items() if k != "image"}))
