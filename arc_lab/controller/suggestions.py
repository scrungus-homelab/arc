"""Only complete, metered chat replies may offer a reviewed action."""

import json
import uuid

from psycopg.types.json import Jsonb

from . import agenda, checks, execution, graph
from .storage import digest, encode

DRAFTS = ("mission", "evaluator")
ACTIONS = ("goal", "guidance", "hypothesis", "investigation")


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


def decide(db, thread, row, data):
    key = uuid.UUID(data["request"])
    msg = db.execute(
        """SELECT request,suggestion,review FROM arc_message
        WHERE thread=%s AND request=%s AND state='answered' FOR UPDATE""",
        (thread["id"], key),
    ).fetchone()
    if not msg or not msg["suggestion"]:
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
