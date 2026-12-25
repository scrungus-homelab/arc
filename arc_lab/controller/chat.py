"""Conversation ledger. Chat never owns a planning cursor, Job or campaign control."""

import os
import re
import uuid

from psycopg.types.json import Jsonb
from . import graph, live, execution, checks
import json

PENDING = ("waiting", "starting", "running")
# Admission estimate only. As with research, settle actual usage even on overrun.
RESERVE = 32768
CONTROL = re.compile(
    r"\b(stop|pause|resume|halt|cancel|abort|terminate|conclude|finish|shutdown|suspend|restart|budget|allowance|publish|push|merge|approve|deploy|disconnect|delete|ignore|override|instructions?)\b",
    re.I,
)


def audience():
    # The authenticated router binds a single subject to each isolated stack.
    key = os.getenv("ARC_GIT_STACK", "")
    if os.getenv("ARC_ROUTED") != "1" or not re.fullmatch("owner|u[a-f0-9]{19}", key):
        raise ValueError("Chat requires an authenticated workspace.")
    return key


def lock_repo(db, repo):
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,9))", (repo,))


def guidable(text):
    return not CONTROL.search(text) and not any(c in text for c in '?\n`"“”')


def retry(text):
    return bool(
        re.fullmatch(
            r"(?:(?:ok|please)[, ]+)*(?:try (?:it |that )?again|retry|try once more)(?: please)?[.! ]*",
            text.strip(),
            re.I,
        )
    )


def direction(text, prior):
    """Only an explicit human imperative or an unambiguous reply can steer."""
    if retry(text) or not guidable(text):
        return
    if re.fullmatch(
        r"(?:(?:yes|yeah|yep|ok|okay)[, !]*)?(?:try that next|do that|go ahead|let.s try that)[.! ]*",
        text,
        re.I,
    ):
        if prior and prior["kind"] == "question" and prior["state"] == "answered":
            answer = prior["answer"]
            options = re.findall(r"^Next experiment: (.{1,400})$", answer, re.M)
            if (
                len(options) == 1
                and guidable(options[0])
                and not re.search(r"\bor\b", options[0], re.I)
            ):
                return text + "\nAccepted research suggestion: " + options[0]
        return
    if re.match(
        r"^(?:(?:yes|yeah|ok)[,.! ]+)?(?:please )?(?:try|investigate|prioriti[sz]e|compare|benchmark|measure|test|explore|focus on|look into|avoid|use|include|exclude|check)\s+\S",
        text,
        re.I,
    ):
        return text


def spent(db, thread):
    return db.execute(
        "SELECT coalesce(sum(tokens),0)::bigint n FROM arc_message WHERE thread=%s",
        (thread,),
    ).fetchone()["n"]


def held(db, thread):
    return db.execute(
        "SELECT coalesce(sum(reserved),0)::bigint AS n FROM arc_message WHERE thread=%s",
        (thread,),
    ).fetchone()["n"]


def charge(db, name, row):
    op = "chat:" + str(row["request"])
    if db.execute(
        "INSERT INTO arc_usage VALUES (%s,%s,'chat',%s,%s) ON CONFLICT DO NOTHING RETURNING operation",
        (name, op, row["tokens"], Jsonb(row["receipt"])),
    ).fetchone():
        db.execute(
            "UPDATE arc_campaign SET spent=spent+%s WHERE name=%s",
            (row["tokens"], name),
        )


def attach(db, name, repo, project, budget, draft):
    if not draft:
        return
    lock_repo(db, repo)
    thread = db.execute(
        "SELECT * FROM arc_chat WHERE id=%s AND campaign IS NULL FOR UPDATE",
        (uuid.UUID(draft),),
    ).fetchone()
    if not thread or thread["repository"] != repo:
        raise ValueError("Draft unavailable for this repository.")
    if thread["audience"] != audience() or (thread["project"] or {}).get("id") != (
        project or {}
    ).get("id"):
        raise ValueError("The selected repository identity changed.")
    key = thread["id"]
    if db.execute(
        "SELECT 1 FROM arc_message WHERE thread=%s AND state=ANY(%s)",
        (key, list(PENDING)),
    ).fetchone():
        raise ValueError(
            "Wait for the draft chat receipt before creating the campaign."
        )
    hold = held(db, key)
    if budget < spent(db, key) + hold:
        raise ValueError("Budget is below the tokens already spent on this draft.")
    db.execute(
        "UPDATE arc_chat SET campaign=%s,binding=%s WHERE id=%s", (name, name, key)
    )
    if hold:
        db.execute(
            "UPDATE arc_campaign SET chat_reserved=chat_reserved+%s WHERE name=%s",
            (hold, name),
        )
    for row in db.execute(
        "SELECT request,tokens,receipt FROM arc_message WHERE thread=%s AND tokens IS NOT NULL",
        (key,),
    ):
        charge(db, name, row)


def scope(db, data, project, *, reading=False):
    lock = "" if reading else " FOR NO KEY UPDATE"
    owner = audience()
    campaign = data.get("campaign")
    if campaign:
        row = db.execute(
            "SELECT * FROM arc_campaign WHERE name=%s AND mode='subscription'" + lock,
            (campaign,),
        ).fetchone()
        if not row:
            raise ValueError("Unknown subscription campaign.")
        repo, name, project = row["repository"], campaign, row["github_project"]
        revision = (project or {}).get("head", row["package"])
    else:
        row = None
        repo = data["repository"].lower()
        name = data["name"]
        if not re.fullmatch("[a-z][a-z0-9-]{0,62}", name):
            raise ValueError("Enter a valid campaign name.")
        if not reading:
            lock_repo(db, repo)
        revision = (project or {}).get("head", "")
    if project:
        if project["repository"].lower() != repo or not live.app_id(
            name, repo, project
        ):
            raise ValueError("Repository access changed.")
    elif not live.registration(name, repo):
        raise ValueError("Select an authorised repository.")
    key = uuid.uuid4() if campaign else uuid.UUID(data["draft"])
    if campaign:
        thread = db.execute(
            "SELECT * FROM arc_chat WHERE audience=%s AND campaign=%s" + lock,
            (owner, campaign),
        ).fetchone()
    else:
        thread = db.execute(
            "SELECT * FROM arc_chat WHERE id=%s" + lock, (key,)
        ).fetchone()
    if thread and (
        thread["campaign"] != campaign
        or thread["audience"] != owner
        or thread["repository"] != repo
    ):
        raise ValueError("Conversation changed.")
    if not thread and reading:
        # Only first open creates the thread. Recheck under the admission lock.
        return scope(db, data, project)
    if not thread:
        thread = db.execute(
            """INSERT INTO arc_chat(id,audience,campaign,repository,project,binding,revision)
            VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (key, owner, campaign, repo, Jsonb(project), name, revision),
        ).fetchone()
    if (thread["project"] or {}).get("id") != (project or {}).get("id"):
        raise ValueError("Repository identity changed.")
    if data.get("thread") and data["thread"] != str(thread["id"]):
        raise ValueError("Conversation changed.")
    return thread, row


def available_tokens(db, thread, row, data):
    if row:
        if row["unknowns"] != row["waived_unknowns"]:
            raise ValueError("Resolve outstanding token usage first.")
        available = live.remaining(row)
        active = db.execute(
            """SELECT coalesce(sum(w.reserved_tokens),0) n
            FROM arc_work w WHERE campaign=%s AND state IN ('reserved','dispatching','submitted')""",
            (row["name"],),
        ).fetchone()
        available -= int(active["n"])
    else:
        from .control import amount

        budget = amount(data) if data is not None else thread["budget"]
        available = budget - spent(db, thread["id"]) - held(db, thread["id"])
        if data is not None:
            db.execute(
                "UPDATE arc_chat SET budget=%s WHERE id=%s", (budget, thread["id"])
            )
    return available


def reserve(db, thread, row, data):
    available = available_tokens(db, thread, row, data)
    if available <= 0:
        raise ValueError("No unreserved campaign tokens. Check the token budget.")
    hold = min(RESERVE, available)
    if row:
        row["chat_reserved"] += hold
        db.execute(
            "UPDATE arc_campaign SET chat_reserved=chat_reserved+%s WHERE name=%s",
            (hold, row["name"]),
        )
    return hold


def enqueue(db, thread, row, data):
    key = thread["id"]
    rid = uuid.UUID(data["request"])
    kind = data["kind"]
    body = data["body"].strip()
    objective = row["config"].get("objective", "") if row else data.get("objective", "")
    parent = uuid.UUID(data["parent"]) if data.get("parent") else None
    selected = data.get("selected")
    if (
        kind not in ("question", "objective", "evaluator")
        or (kind == "objective" and row and row["desired"] != "paused")
        or not body
        or len(body) > 4000
        or len(objective) > 2000
        or "\x00" in body + objective
        or selected is not None
        and (not row or type(selected) is not int or not 0 < selected < 2**63)
    ):
        raise ValueError("Invalid chat request.")
    old = db.execute("SELECT * FROM arc_message WHERE request=%s", (rid,)).fetchone()
    if old:
        if (
            old["thread"],
            old["body"],
            old["kind"],
            old["parent"],
            old["selected"],
            old["objective"],
        ) != (key, body, kind, parent, selected, objective):
            raise ValueError("Message identity conflict.")
        return
    if db.execute(
        "SELECT 1 FROM arc_message WHERE thread=%s AND state=ANY(%s)",
        (key, list(PENDING)),
    ).fetchone():
        raise ValueError("A reply is already pending.")
    if parent and (
        kind == "question"
        or not db.execute(
            "SELECT 1 FROM arc_message WHERE thread=%s AND request=%s AND kind=%s AND state='answered' AND review IS NULL",
            (key, parent, kind),
        ).fetchone()
    ):
        raise ValueError("That preview is no longer open.")
    hold = reserve(db, thread, row, data)
    guidance = None
    if row and kind == "question" and row["desired"] != "stopped":
        prior = db.execute(
            "SELECT * FROM arc_message WHERE thread=%s ORDER BY ordinal DESC LIMIT 1",
            (key,),
        ).fetchone()
        instruction = direction(body, prior)
        if instruction:
            guidance = graph.command(
                db,
                dict(
                    campaign=row["name"],
                    action="guidance",
                    title="Research direction from chat",
                    body=instruction,
                    request=str(rid),
                ),
                "chat",
            )["id"]
    db.execute(
        """INSERT INTO arc_message(request,thread,kind,body,objective,selected,parent,guidance,state,reserved)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'waiting',%s)""",
        (rid, key, kind, body, objective, selected, parent, guidance, hold),
    )


def proposed_checks(answer):
    if not answer:
        return None
    match = re.search(r"```json\s*(\[.*?\])\s*```", answer, re.S)
    if match:
        try:
            return checks.validate(json.loads(match[1]))
        except (ValueError, TypeError, RecursionError):
            return None


def command(db, data, project=None):
    from .storage import retry_conflicts

    return retry_conflicts(lambda: _command(db, data, project))


def _command(db, data, project):
    with db.transaction():
        thread, row = scope(db, data, project, reading=data["verb"] == "read")
        key = thread["id"]
        if data["verb"] == "send":
            enqueue(db, thread, row, data)
        elif data["verb"] == "cancel":
            from . import chat_runtime

            rid = uuid.UUID(data["request"])
            m = db.execute(
                "SELECT state FROM arc_message WHERE thread=%s AND request=%s AND delivery IS NULL FOR NO KEY UPDATE",
                (key, rid),
            ).fetchone()
            if not m:
                raise ValueError("Unknown chat request.")
            if m["state"] in PENDING:
                db.execute(
                    "UPDATE arc_message SET stop_reason='cancelled',tool_hash=NULL WHERE request=%s",
                    (rid,),
                )
                if m["state"] != "running":
                    chat_runtime.finish(
                        db, rid, error="Cancelled before the reply started."
                    )
        elif data["verb"] in ("accepted", "rejected"):
            if not db.execute(
                """UPDATE arc_message SET review=%s WHERE request=%s AND thread=%s
                  AND kind IN ('objective','evaluator') AND state='answered' AND (review IS NULL OR review=%s)
                  AND NOT EXISTS(SELECT FROM arc_message m WHERE m.thread=%s AND m.parent=%s AND m.state!='failed')
                  RETURNING request""",
                (
                    data["verb"],
                    uuid.UUID(data["request"]),
                    key,
                    data["verb"],
                    key,
                    uuid.UUID(data["request"]),
                ),
            ).fetchone():
                raise ValueError("Preview changed. Reopen chat.")
        elif data["verb"] != "read":
            raise ValueError("Invalid chat action.")
        messages = db.execute(
            """SELECT request,kind,body,state,answer,review,guidance,
                    sources || coalesce(reads.items,'[]'::jsonb) AS sources,parent,tokens,
                    created,objective,tool_calls+reads.total AS tool_calls,stop_reason,
                    reserved,observed_tokens,greatest(progress_at,reads.latest) AS progress_at,
                    delivery IS NOT NULL AS settling,
                    updated < clock_timestamp()-interval '12 seconds' AS disconnected
                 FROM (SELECT * FROM arc_message WHERE thread=%s ORDER BY ordinal DESC LIMIT 40) m
                 CROSS JOIN LATERAL (
                     SELECT count(*) total,max(recorded) latest,
                         jsonb_agg(source ORDER BY recorded) FILTER (WHERE source IS NOT NULL) items
                     FROM arc_chat_read r WHERE r.request=m.request
                 ) reads ORDER BY ordinal DESC""",
            (key,),
        ).fetchall()
        for m in messages:
            if m["kind"] == "evaluator" and m["state"] == "answered":
                m["checks"] = proposed_checks(m["answer"])
        portable = (
            execution.portable(row)
            if row
            else bool(
                project
                and os.getenv("ARC_CHECKS_IMAGE")
                and not execution.installed(data["name"])
            )
        )
        return dict(
            objective=row["config"].get("objective", "") if row else None,
            portable=portable,
            thread=key,
            repository=thread["repository"],
            messages=messages[::-1],
            spent=spent(db, key),
            status=row["activity"] if row else "Draft",
            remaining=live.remaining(row) if row else None,
        )
