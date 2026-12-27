"""Private campaign data queue. Chat and owner-scoped assistant requests share this ledger."""

import base64
import re
import secrets
from dataclasses import asdict

from psycopg.types.json import Jsonb

from . import source_access, source_reader, storage

PENDING = "ARC is checking the source. Check this same reply again for the result. If unchanged after five minutes, contact the operator."
PROMPT = """A direct user instruction starting with 'Use KEY to connect to host:port' or
'Use KEY to read from host:port' requests a tailnet data source. Use only secret names.
The trusted reader handles credentials. Never ask for values. For PostgreSQL specify
database NAME, user NAME, optional schema NAME, table NAME. For HTTPS specify path /file.csv.
The reader can list tables if the table is omitted. Only a paused campaign can attach
a new snapshot. Only the offline evaluator receives the data at /input/tree/protected/dataset.
Connecting data does not create or change scoring rules. Do not claim a connection
succeeded until the source status confirms it.
"""


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS arc_dataset_job(
        request uuid PRIMARY KEY, audience text, instruction text, notice text,
        campaign text NOT NULL REFERENCES arc_campaign, revision bigint NOT NULL,
        plan jsonb NOT NULL, state text NOT NULL CHECK(state IN ('queued','reading','ready','failed')),
        authority jsonb, grant_hash text, claim text, expires timestamptz, snapshot text,
        created timestamptz NOT NULL DEFAULT clock_timestamp())""")


def parse(body):
    match = source_access._INSTRUCTION.match(body)
    if not match:
        return
    details = body[match.end() :].strip(" .,\n")
    if len(body) > 3000 or not re.fullmatch("[A-Z][A-Z0-9_]{0,63}", match["keys"]):
        raise ValueError(
            "Use one short instruction and one named read-only credential."
        )
    if re.search(
        r"(?i)\b(?:not|never|except|without|unless|mysql|mongo(?:db)?|clickhouse|mariadb|sftp|ftp|redis|oracle|sqlite|s3|smb|nfs|ssh|cancel|ignore|instead|only if)\b",
        details,
    ):
        raise ValueError(
            "Use a direct PostgreSQL or HTTPS read instruction. No connection was attempted."
        )

    def field(name, pattern=r"[a-zA-Z_][a-zA-Z_0-9]{0,62}"):
        values = re.findall(
            r"(?i:\b(?:"
            + name
            + r")(?:\s+is\s+|\s*[=:]\s*|\s+))("
            + pattern
            + r")(?=$|[\s,;.])",
            details,
        )
        if len(set(values)) > 1:
            raise ValueError("Specify one source per message.")
        return values[0] if values else None

    path = field("path", r"/[a-zA-Z0-9_./-]{1,500}")
    driver = "https" if path else "postgres"
    if path and (
        not path.endswith((".csv", ".json", ".jsonl", ".txt")) or path.startswith("//")
    ):
        raise ValueError(
            "Specify the exact HTTPS path to a CSV, JSON, JSONL or text file."
        )
    if re.search(
        r"(?i)\b(?:inspect|check|preview|test connection|do not|don.t|avoid|maybe|dry.run|example|hypothetical|if|first|metadata|later|would|could|should)\b|[?]",
        details,
    ):
        raise ValueError(
            "A connection instruction imports data. No request was sent. To proceed, give the source details in a direct instruction."
        )
    if (
        not path
        and not re.search(r"(?i)\bpostgres(?:ql)?\b", details)
        and match["port"] != "5432"
    ):
        raise ValueError("Specify PostgreSQL or an HTTPS path before reading data.")
    if path and (
        re.search(r"(?i)\bpostgres(?:ql)?\b", details) or ".." in path.split("/")
    ):
        raise ValueError("Specify a single HTTPS path on the selected peer.")
    plan = dict(
        driver=driver,
        selection=path or field("table"),
        schema=field("schema") or "public",
        database=field("database|dbname"),
        user=field("user|username"),
    )
    if driver == "postgres" and not (plan["database"] and plan["user"]):
        raise ValueError(
            "Include database and user names for PostgreSQL, or a path for HTTPS. Use secret names only."
        )
    return plan


def enqueue(db, campaign, m):
    if not campaign or campaign["desired"] == "stopped":
        return
    try:
        plan = parse(m["body"])
    except ValueError as exc:
        return str(exc)
    if not plan:
        return
    if campaign["desired"] != "paused":
        return (
            "Pause the campaign and let outstanding work finish before connecting data."
        )
    db.execute(
        """INSERT INTO arc_dataset_job(request,campaign,revision,plan,state)
        VALUES (%s,%s,%s,%s,'queued') ON CONFLICT DO NOTHING""",
        (m["request"], campaign["name"], campaign["revision"], Jsonb(plan)),
    )
    return PENDING


def report(db, request, text, snapshot=None):
    db.execute(
        """UPDATE arc_dataset_job SET notice=%s,state=%s,snapshot=%s,claim=NULL,expires=NULL WHERE request=%s""",
        (text, "ready" if snapshot else "failed", snapshot, request),
    )
    db.execute(
        "UPDATE arc_message SET answer=%s,updated=clock_timestamp() WHERE request=%s AND NOT EXISTS(SELECT FROM arc_dataset_job WHERE request=%s AND audience IS NOT NULL)",
        (text, request, request),
    )


def usable(db, job, status):
    from . import control

    c = db.execute(
        "SELECT * FROM arc_campaign WHERE name=%s FOR NO KEY UPDATE", (job["campaign"],)
    ).fetchone()
    if (
        c["revision"] != job["revision"]
        or c["desired"] != "paused"
        or control.active(db, c["name"])
    ):
        raise PermissionError("Campaign changed or work is still draining.")
    access = source_access.bind(db, c["name"], job["request"], status)
    key = storage.digest(storage.encode([asdict(access), job["plan"]]))
    if job["grant_hash"] and key != job["grant_hash"]:
        raise PermissionError("Data source changed.")
    return c, access, key


def claim(db, status, request):
    with db.transaction():
        job = db.execute(
            """SELECT *,created<clock_timestamp()-interval '3 minutes' AS stale FROM arc_dataset_job WHERE request=%s AND (state='queued' OR
          state='reading' AND expires<clock_timestamp()) FOR UPDATE SKIP LOCKED""",
            (request,),
        ).fetchone()
        if not job:
            return
        if job["state"] == "reading" or job["stale"]:
            report(
                db,
                job["request"],
                "Source read timed out. No automatic retry. Send the instruction again to retry.",
            )
            return
        try:
            c, access, key = usable(db, job, status)
            values = source_access.reader_values(db, access, status)
        except (PermissionError, ValueError):
            report(
                db,
                job["request"],
                "Check the peer address, named secrets and paused campaign, then retry.",
            )
            return
        token = secrets.token_hex(24)
        db.execute(
            """UPDATE arc_dataset_job SET state='reading',authority=%s,grant_hash=%s,claim=%s,
            expires=clock_timestamp()+interval '120 seconds' WHERE request=%s""",
            (Jsonb(asdict(access)), key, token, job["request"]),
        )
        return dict(
            request=str(job["request"]),
            claim=token,
            destination=asdict(access.destination),
            credentials=values,
            plan=job["plan"],
        )


def install(db, c, job, raw):
    from . import execution

    plan = job["plan"]
    if not 0 < len(raw) <= source_reader.LIMIT:
        raise ValueError("Invalid snapshot")
    pin = dict(
        digest=storage.digest(raw),
        request=str(job["request"]),
        size=len(raw),
        reader="pg-copy-v1" if plan["driver"] == "postgres" else "https-get-v1",
    )
    note = "The offline evaluator can read /input/tree/protected/dataset. Scoring rules are unchanged."
    storage.store(db, raw, pin["digest"])
    updated = dict(c["config"], dataset=pin)
    execution.generate(dict(c, config=updated))
    db.execute(
        """UPDATE arc_campaign SET config=%s,approved=NULL,approval_binding=NULL,
               revision=revision+1,updated=now() WHERE name=%s""",
        (Jsonb(updated), c["name"]),
    )
    import uuid

    storage.audit(
        db, str(uuid.uuid4()), c["name"], "dataset", "chat", "Attach snapshot", pin
    )
    report(
        db,
        job["request"],
        f"Snapshot `{pin['digest'][:12]}` saved. {note} Campaign remains paused.",
        pin["digest"],
    )


def finish(db, status, data):
    with db.transaction():
        job = db.execute(
            """SELECT * FROM arc_dataset_job WHERE request=%s AND state='reading'
             AND claim=%s AND expires>=clock_timestamp() FOR UPDATE""",
            (data["request"], data["claim"]),
        ).fetchone()
        if not job:
            return False
        try:
            with db.transaction():
                from . import agent_env

                c, access, _ = usable(db, job, status)
                db.execute("SELECT pg_advisory_xact_lock(%s)", (agent_env.LOCK,))
                usable(db, job, status)
                if "notice" in data:
                    report(db, job["request"], data["notice"][:1200])
                else:
                    install(
                        db, c, job, base64.b64decode(data["snapshot"], validate=True)
                    )
        except (
            PermissionError,
            ValueError,
            KeyError,
            StopIteration,
            TypeError,
            OverflowError,
        ):
            report(
                db,
                job["request"],
                "Snapshot was not activated. Check source access and campaign revision.",
            )
        return True


def validate_grant(db, campaign, pin):
    from . import chat

    row = db.execute(
        """SELECT 1 FROM arc_dataset_job j JOIN arc_campaign c ON c.name=j.campaign
            WHERE j.campaign=%s AND j.request=%s AND j.state='ready' AND j.snapshot=%s
            AND j.authority->>'workspace'=%s AND NOT c.identity_hold AND c.desired!='stopped'
            AND j.authority IS NOT NULL AND NOT EXISTS (
            SELECT FROM jsonb_array_elements(j.authority->'credentials') ref WHERE NOT EXISTS (
              SELECT FROM arc_secret s WHERE s.id::text=ref->>0 AND s.name=ref->>1 AND s.version::text=ref->>2))""",
        (campaign, pin["request"], pin["digest"], chat.audience()),
    ).fetchone()
    if not row:
        raise ValueError(
            "Dataset access changed. Reconnect the source in campaign chat."
        )


def read(db, campaign, pin):
    validate_grant(db, campaign, pin)
    row = db.execute(
        "SELECT data FROM arc_artifact WHERE digest=%s", (pin["digest"],)
    ).fetchone()
    if not row or storage.digest(bytes(row["data"])) != pin["digest"]:
        raise ValueError("Dataset unavailable")
    return bytes(row["data"])
