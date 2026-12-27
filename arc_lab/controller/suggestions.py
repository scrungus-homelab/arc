"""Only complete, metered chat replies may offer a reviewed action."""

import json
import re
import uuid

from psycopg.types.json import Jsonb

from . import agenda, checks, execution, graph
from .storage import digest, encode

DRAFTS = ("mission", "evaluator")
ACTIONS = ("goal", "guidance", "hypothesis", "investigation")
MARKER = "\n```arc-suggestion\n"
PROMPT = """
Answer normally. For a clear request to change direction or save an idea, optionally
append ONE final fenced arc-suggestion JSON object. For exploration or ambiguity
ask questions instead. Never infer consent or broaden scope. Example:
```arc-suggestion
{"kind":"goal","change":"focus","body":"Study short queries","why":"You asked to prioritise short queries."}
```
Allowed kinds: mission (new mission text), evaluator (body is a string containing a JSON
array of path,test,value checks using contains,excludes,equals or json-equals),
goal, guidance (advice), hypothesis (save an idea), investigation (queue a test).
Only suggest a mission when the user explicitly asks to change the campaign mission.
Never turn an evaluator design or its implementation into a mission.
In setup use only mission or evaluator. Only goal cards take change (focus, add,
defer, withdraw or reopen) and optionally goal (existing numeric ID). Omit goal for a
new focus. Cite supporting user quotes with their message ordinals and relevant
evidence node IDs in why. Prefer later corrections. Ask if excerpts are truncated
or contradictory and the latest intent is unclear. Respect rejected suggestions.
For evaluator requests or agenda.waiting.missing_evaluator, inspect the mission, prior
research and existing tests. Clarify campaign versus experiment scope before choosing a target.
Keep all protected checks. Offer an evaluator card only for an explicit file-content goal.
For behavior, performance or research outcomes, explain the baseline, evidence and method
(tests, benchmark, replay or forward observation). Explain what needs review. Draft evaluator can continue this reply with its original brief. Never substitute manifest text or a hash for a measured outcome.
A mission or evaluator is a draft. Never claim a suggestion has been applied.
"""


def validate(card):
    kind = card["kind"]
    keys = {"kind", "body", "why"}
    if kind == "goal":
        keys.update(("change", "goal"))
        if card["change"] not in ("focus", "add", "defer", "withdraw", "reopen"):
            raise ValueError("Unknown goal action")
        if "goal" in card and (
            type(card["goal"]) is not int or not 0 < card["goal"] < 2**63
        ):
            raise ValueError("Invalid goal")
        if card["change"] in ("defer", "withdraw", "reopen") and not card.get("goal"):
            raise ValueError("Choose an existing goal")
    if kind not in DRAFTS + ACTIONS or set(card) - keys:
        raise ValueError("Unsupported suggestion")
    for key, limit in (("why", 1000), ("body", 4000 if kind == "evaluator" else 2000)):
        v = card[key]
        if type(v) is not str or not v.strip() or len(v) > limit or "\x00" in v:
            raise ValueError("Check the suggestion text")
        v.encode("utf-8")
    if kind == "evaluator":
        checks.validate(json.loads(card["body"]))


def impact(db, row, card):
    kind = card["kind"]
    if kind in DRAFTS:
        if (
            kind == "evaluator"
            and row
            and (execution.grant_for(row) is not None or row["config"].get("program"))
        ):
            raise ValueError("Fixed evaluation contract")
        return dict(draft=True, mission=row["config"].get("objective") if row else None)
    if not row or row["desired"] == "stopped":
        raise ValueError("Choose a campaign first")
    a = agenda.read(db, row["name"])
    if not a:
        raise ValueError("Configure a mission first")
    target = card.get("goal")
    title = None
    if target:
        g = db.execute(
            "SELECT title FROM arc_goal WHERE campaign=%s AND id=%s",
            (row["name"], target),
        ).fetchone()
        if not g:
            raise ValueError("Goal changed")
        title = g["title"]
    if kind == "investigation" and not a["focus"]:
        raise ValueError("Choose a focus first")
    change = card.get("change")
    displaces = kind == "goal" and (
        (change in ("focus", "reopen") and target != a["focus"])
        or (change in ("withdraw", "defer") and target == a["focus"])
    )
    work = []
    if displaces:
        work = db.execute(
            """SELECT id,status,revision FROM arc_frontier WHERE campaign=%s
          AND goal=%s AND status IN ('active','queued') ORDER BY id""",
            (row["name"], a["focus"]),
        ).fetchall()
    return dict(
        agenda_revision=a["revision"],
        campaign_revision=row["revision"],
        target=title,
        focus=a["focus"],
        paused=row["desired"] == "paused",
        queued=sum(w["status"] == "queued" for w in work),
        active=sum(w["status"] == "active" for w in work),
        work=digest(encode(work)),
        wakes=bool(a["waiting"] and row["desired"] == "running"),
    )


def fingerprint(card):
    return digest(
        encode(
            [
                card["kind"],
                card.get("change"),
                card.get("goal"),
                " ".join(card["body"].casefold().split()),
            ]
        )
    )


def extract(db, row, m, text):
    answer, marker, tail = text.partition(MARKER)
    if not marker or not answer.strip():
        return text, None
    try:
        if not tail.rstrip().endswith("```"):
            return answer, None
        card = json.loads(tail.rstrip()[:-3])
        if not isinstance(card, dict) or any("\x00" in str(s) for s in card.values()):
            return answer, None
        validate(card)
        preview = impact(db, row, card)
        identity = fingerprint(card)
        dismissed = db.execute(
            """SELECT body FROM arc_message WHERE thread=%s AND review='rejected'
            AND suggestion->>'identity'=%s ORDER BY ordinal DESC LIMIT 1""",
            (m["thread"], identity),
        ).fetchone()
        if dismissed:
            request = " ".join(m["body"].casefold().split())
            previous = " ".join(dismissed["body"].casefold().split())
            if request == previous or not re.search(
                r"\b(revisit|reconsider|bring back|suggest again|changed my mind)\b",
                request,
            ):
                return answer, None
        return answer.rstrip(), dict(
            payload=card, version=1, impact=preview, identity=identity
        )
    except (
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        RecursionError,
        OverflowError,
    ):
        return answer.rstrip(), None


def misrouted(db, message):
    """Older clients lost the evaluator intent on the next ordinary send."""
    if (
        message["review"]
        or (message["suggestion"] or {}).get("payload", {}).get("kind") != "mission"
    ):
        return False
    prior = db.execute(
        """SELECT p.kind,p.answer LIKE 'Question:%%' AS clarification
        FROM arc_message m JOIN arc_message p ON p.thread=m.thread AND p.ordinal<m.ordinal
        WHERE m.request=%s AND m.kind='question' AND p.state='answered'
        ORDER BY p.ordinal DESC LIMIT 1""",
        (message["request"],),
    ).fetchone()
    return bool(prior and prior["kind"] == "evaluator" and prior["clarification"])


def decide(db, thread, row, data):
    key = uuid.UUID(data["request"])
    msg = db.execute(
        """SELECT request,suggestion,review FROM arc_message
        WHERE thread=%s AND request=%s AND state='answered' FOR UPDATE""",
        (thread["id"], key),
    ).fetchone()
    if not msg or not msg["suggestion"] or misrouted(db, msg):
        raise ValueError("Unknown suggestion")
    saved = msg["suggestion"]
    verb = data["verb"]
    review = {"dismiss": "rejected", "accept": "accepted", "edit": None}[verb]
    if (
        msg["review"]
        and msg["review"] == review
        and saved["version"] == data["version"]
    ):
        return
    if msg["review"] or saved["version"] != data["version"]:
        raise ValueError("Suggestion changed. Refresh chat.")
    card = saved["payload"]
    if verb == "edit":
        card["body"] = data["body"]
        validate(card)
        saved["identity"] = fingerprint(card)
        saved["version"] += 1
        saved["impact"] = impact(db, row, card)
    elif verb == "accept":
        if impact(db, row, card) != saved["impact"]:
            raise ValueError(
                "Campaign changed. Edit and preview again before accepting."
            )
        kind = card["kind"]
        if kind not in DRAFTS:
            action = dict(
                campaign=row["name"],
                request=str(uuid.uuid5(key, "accept")),
                action="goals.apply" if kind == "goal" else kind,
                body=card["body"],
                title=card["body"].strip()[:160],
                campaign_revision=row["revision"],
                agenda_revision=saved["impact"]["agenda_revision"],
            )
            if kind == "goal":
                action.update(change=card["change"], goal=card.get("goal"))
            saved["result"] = graph.command(db, action, "chat")
    db.execute(
        "UPDATE arc_message SET suggestion=%s,review=%s WHERE request=%s",
        (Jsonb(saved), review, key),
    )
