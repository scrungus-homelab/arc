"""Thread-owned chat uploads. Never interpret a filename as a path."""

import base64
import re
import uuid

LIMIT = 20 << 20


def lookup(db, thread, request):
    if isinstance(request, str):
        row = db.execute(
            """SELECT request,body,answer,state,attachments FROM arc_message
               WHERE thread=%s AND request=%s""",
            (thread, uuid.UUID(request)),
        ).fetchone()
        if row:
            return row
    raise ValueError("Message unavailable in this conversation.")


def quote(db, thread, reply):
    if reply is None:
        return None
    if isinstance(reply, dict):
        target = lookup(db, thread, reply.get("request"))
        role = reply.get("role")
        if role == "user" or (
            role == "assistant" and target["answer"] and target["state"] == "answered"
        ):
            text = (
                target["answer"]
                if role == "assistant"
                else target["body"]
                or ", ".join(f["name"] for f in target["attachments"])
            )
            return {"request": str(target["request"]), "role": role, "text": text[:200]}
    raise ValueError("Invalid reply target.")


def content(db, request, index):
    return db.execute(
        "SELECT content FROM arc_chat_file WHERE request=%s AND position=%s",
        (request, index),
    ).fetchone()["content"]


def existing(db, thread, file, remaining=LIMIT):
    target = lookup(db, thread, file.get("request"))
    index = file.get("index")
    if type(index) is not int or not 0 <= index < len(target["attachments"]):
        raise ValueError("Attachment unavailable.")
    meta = target["attachments"][index]
    if meta["size"] > remaining:
        raise ValueError("Attachments exceed 20 MiB.")
    return meta["name"], content(db, target["request"], index)


def encoded(raw):
    return base64.b64encode(raw).decode("ascii")


def prepare(db, thread, items):
    if not isinstance(items, list) or len(items) > 10:
        raise ValueError("Attach at most 10 files.")
    files, blobs = [], []
    remaining = LIMIT
    for file in items:
        if not isinstance(file, dict) or not file:
            raise ValueError("Invalid attachment.")
        if "data" in file:
            name = file.get("name")
            if (
                not isinstance(name, str)
                or not 1 <= len(name) <= 255
                or name.strip() in ("", ".", "..")
                or re.search(r"[/\\\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", name)
                or not isinstance(file["data"], str)
            ):
                raise ValueError("Invalid filename or attachment.")
            raw = base64.b64decode(file["data"], validate=True)
        else:
            name, raw = existing(db, thread, file, remaining)
        remaining -= len(raw)
        if remaining < 0:
            raise ValueError("Attachments exceed 20 MiB.")
        files.append({"name": name, "size": len(raw)})
        if mime := image_type(raw):
            files[-1]["image_type"] = mime
        blobs.append(raw)
    return files, blobs


def image_type(raw):
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        return "image/webp"


def inventory(db, request, offset=0):
    """Page through this turn's uploads, independent of the transcript window."""
    rows = db.execute(
        """SELECT m.ordinal AS message, (f.n-1)::int AS position, f.meta
           FROM arc_message current_turn
           JOIN arc_message m ON m.thread=current_turn.thread
               AND m.ordinal<=current_turn.ordinal
           CROSS JOIN LATERAL jsonb_array_elements(m.attachments)
               WITH ORDINALITY AS f(meta,n)
           WHERE current_turn.request=%s AND m.attachments <> '[]'::jsonb
           ORDER BY m.ordinal DESC,f.n LIMIT 9 OFFSET %s""",
        (request, offset),
    ).fetchall()
    return {
        "files": [
            {"message": r["message"], "position": r["position"], **r["meta"]}
            for r in rows[:8]
        ],
        "next_offset": offset + 8 if len(rows) > 8 else None,
    }


def read(db, request, message, position, offset=0):
    row = db.execute(
        """SELECT f.content FROM arc_message current_turn
           JOIN arc_message m ON m.thread=current_turn.thread AND m.ordinal<=current_turn.ordinal
           JOIN arc_chat_file f ON f.request=m.request
           WHERE current_turn.request=%s AND m.ordinal=%s AND f.position=%s""",
        (request, message, position),
    ).fetchone()
    if not row:
        raise ValueError("Attachment unavailable.")
    text = decode(row["content"])
    if text is None:
        return {"error": "Not UTF-8 text. For an image, refer to its filename in chat."}
    # Bound the escaped JSON tool response even for non-BMP text.
    end = offset + 2400
    return {"text": text[offset:end], "next_offset": end if end < len(text) else None}


def decode(raw):
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    return text if "\x00" not in text else None


def enrich(db, m, context, images):
    """Keep bytes out of transcript reads, history and the textual prompt."""
    remaining = LIMIT
    chars = 48000

    def describe(row):
        nonlocal remaining, chars
        result = []
        for i, meta in enumerate(row.get("attachments") or []):
            entry = dict(meta)
            result.append(entry)
            if meta["size"] > remaining:
                entry["omitted"] = "combined file limit"
                continue
            remaining -= meta["size"]
            raw = content(db, row["request"], i)
            mime = image_type(raw)
            if mime:
                images.append("data:" + mime + ";base64," + encoded(raw))
                entry["image"] = len(images)
            else:
                text = decode(raw)
                if text is None:
                    entry["omitted"] = "binary format"
                else:
                    entry.update(text=text[:chars], truncated=len(text) > chars)
                    chars -= len(entry["text"])
        return result

    if m.get("attachments"):
        context["attachments"] = describe(m)
    if reply := m.get("reply_to"):
        row = lookup(db, m["thread"], reply["request"])
        user = reply["role"] == "user"
        text = row["body"] if user else row["answer"]
        context["reply_to"] = dict(
            reply,
            text=text[:32000],
            truncated=len(text) > 32000,
            attachments=describe(row) if user else [],
        )

    if not m.get("request"):
        return
    catalog = inventory(db, m["request"])
    if not catalog["files"]:
        return
    context["chat_uploads"] = catalog
    if m.get("attachments") or m.get("reply_to"):
        return
    # Rebuild on every turn, even if the previous Codex process has exited.
    # Prefer an explicitly named upload over an unrelated recent one.
    row = db.execute(
        """SELECT request,ordinal,attachments FROM arc_message
           WHERE thread=%s AND ordinal<%s AND attachments <> '[]'::jsonb
           AND EXISTS (SELECT FROM jsonb_array_elements(attachments) a
                       WHERE strpos(lower(%s),lower(a->>'name'))>0)
           ORDER BY ordinal DESC LIMIT 1""",
        (m["thread"], m["ordinal"], m["body"]),
    ).fetchone()
    if not row:
        row = db.execute(
            """SELECT request,ordinal,attachments FROM arc_message
               WHERE thread=%s AND ordinal<%s ORDER BY ordinal DESC LIMIT 1""",
            (m["thread"], m["ordinal"]),
        ).fetchone()
    if row and row["attachments"]:
        context["prior_upload"] = {"message": row["ordinal"], "files": describe(row)}
