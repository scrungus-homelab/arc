"""One warm, independently admitted chat Job per authenticated workspace."""

import logging
import os
import ssl
import threading
import time
import uuid

from psycopg.types.json import Jsonb
from ..token_usage import counts
from . import chat, chat_context, device, pairing, transfer
from .jobs import SERVICE
from .live_jobs import Runtime
from .storage import connect, digest, encode

LOG = logging.getLogger(__name__)


def job(image):
    # Reuse the projected Pod identity. No request contents, bearer tokens or
    # repository material enter the Kubernetes API, logs or termination message.
    body = pairing.login_job(image, "probe")
    name = "arc-chat-" + str(uuid.uuid4())
    key = digest(encode(["chat-v1", name, image]))
    body["metadata"].update(
        name=name, labels={"arc.io/chat": "v1"}, annotations={"arc.io/spec": key}
    )
    template = body["spec"]["template"]
    template["metadata"]["labels"] = {"app": "arc-subscription", "arc.io/chat": "v1"}
    pod = template["spec"]
    pod["containers"][0]["args"] = ["chat-v1", key]
    pod["volumes"][-1]["projected"]["sources"][0]["secret"]["name"] = (
        "arc-transfer-tls" + os.getenv("ARC_TLS_SUFFIX", "")
    )
    return body


def finish(db, key, result=None, error=None):
    """Settle once, releasing only this message's reservation."""
    with db.transaction():
        db.execute(
            """SELECT c.name FROM arc_campaign c JOIN arc_chat t ON t.campaign=c.name
             JOIN arc_message m ON m.thread=t.id WHERE m.request=%s FOR UPDATE OF c""",
            (key,),
        )
        m = db.execute(
            "SELECT * FROM arc_message WHERE request=%s FOR UPDATE", (key,)
        ).fetchone()
        if not m or m["state"] not in chat.PENDING:
            return
        t = db.execute(
            "SELECT * FROM arc_chat WHERE id=%s FOR UPDATE", (m["thread"],)
        ).fetchone()
        tokens = receipt = None
        text = error or "Chat could not start. Check the Codex connection."
        state = "failed"
        if result:
            usage = counts(result["usage"])
            if (
                not usage
                or not result["turn"]
                or not result["thread"]
                or not 0 < sum(usage) < 10**10
            ):
                raise ValueError("Invalid chat receipt.")
            tokens = sum(usage)
            receipt = dict(
                usage=result["usage"],
                receipt=digest(encode([result["thread"], result["turn"]])),
            )
            if (
                result["state"] == "finished"
                and isinstance(result["text"], str)
                and 0 < len(result["text"]) <= 65536
            ):
                state, text = "answered", result["text"].replace("\x00", "")
            else:
                text = "The reply was incomplete. Usage was recorded."
        if t["campaign"]:
            db.execute(
                "UPDATE arc_campaign SET chat_reserved=chat_reserved-%s WHERE name=%s",
                (m["reserved"], t["campaign"]),
            )
            if tokens:
                chat.charge(db, t["campaign"], dict(m, tokens=tokens, receipt=receipt))
        db.execute(
            """UPDATE arc_message SET tool_hash=NULL,state=%s,answer=%s,receipt=%s,tokens=%s,reserved=0,updated=now()
                 WHERE request=%s""",
            (state, text, Jsonb(receipt), tokens, key),
        )


def claim(db, only=None):
    with db.transaction():
        if db.execute(
            "SELECT 1 FROM arc_message WHERE state IN ('running','starting','unknown')"
        ).fetchone():
            return
        m = db.execute(
            "SELECT * FROM arc_message WHERE state='waiting' ORDER BY ordinal LIMIT 1 FOR UPDATE SKIP LOCKED"
        ).fetchone()
        if not m or only and m["thread"] != only:
            return
        db.execute(
            "UPDATE arc_message SET state='starting',updated=now() WHERE request=%s",
            (m["request"],),
        )
        return m


def call(db, channel, m, packet):
    key = str(m["request"])
    transfer.send(channel, encode(dict(packet, request=key, thread=str(m["thread"]))))
    partial = ""
    last = 0
    while True:
        response = device.receive(channel, 1 << 20)
        if response.get("request") != key:
            raise ValueError("Unexpected chat message.")
        if "result" in response:
            finish(db, key, response["result"])
            return bool(
                response["result"] and response["result"]["state"] == "finished"
            )
        partial = (partial + response["delta"])[:65536]
        if time.monotonic() - last > 0.35:
            db.execute(
                "UPDATE arc_message SET answer=%s WHERE request=%s AND state='running'",
                (partial.replace("\x00", ""), key),
            )
            last = time.monotonic()


class Service:
    def __init__(self, image, driver):
        self.image = image
        self.driver = driver
        self.cancel = pairing.Cancellation()
        self.wake = threading.Event()

    def wait(self, seconds):
        self.wake.wait(seconds)
        self.wake.clear()

    def work(self, db, m):
        t = db.execute("SELECT * FROM arc_chat WHERE id=%s", (m["thread"],)).fetchone()
        if t["audience"] != chat.audience():
            raise ValueError("Wrong workspace.")
        first = m

        def run(channel, identity):
            device.check(device.receive(channel) == ["chat-v1", *identity])
            channel.settimeout(115)
            deadline = time.monotonic() + 135
            m = first
            for index in range(15):
                if m["state"] in ("running", "unknown"):
                    call(db, channel, m, dict(recover=True))
                    break
                from contextlib import ExitStack

                with ExitStack() as stack:
                    t.update(_stack=stack, _warm=index > 0)
                    try:
                        prompt, sources = chat_context.build(db, t, m)
                    except chat_context.ContextError as exc:
                        finish(db, m["request"], error=str(exc))
                        break
                    except ValueError:
                        finish(
                            db,
                            m["request"],
                            error="ARC could not prepare the chat context. Retry your message.",
                        )
                        break
                    allowance = chat.spent(db, t["id"]) + m["reserved"]
                    packet = dict(message=prompt, allowance=allowance)
                    tool_hash = None
                    if os.getenv("ARC_MCP_HOST"):
                        from .mcp import api

                        api.configure(packet)
                        row = db.execute(
                            "SELECT * FROM arc_campaign WHERE name=%s", (t["campaign"],)
                        ).fetchone()
                        packet["mcp"]["profile"] = (
                            api.chat_profile(row)[0] if row else "chat_draft"
                        )
                        tool_hash = digest(packet["mcp"]["token"].encode())
                    if not db.execute(
                        """UPDATE arc_message SET state='running',sources=%s,tool_hash=%s,updated=now()
                            WHERE request=%s AND state='starting' RETURNING request""",
                        (Jsonb(sources), tool_hash, m["request"]),
                    ).fetchone():
                        break
                    if not call(db, channel, m, packet):
                        return
                if index == 14:
                    break
                until = min(deadline, time.monotonic() + 30)
                m = None
                while not self.cancel.is_set() and time.monotonic() < until:
                    # Creation transfers the transcript, but a campaign needs a
                    # new process with its own authenticated read capabilities.
                    if (
                        not t["campaign"]
                        and db.execute(
                            "SELECT campaign FROM arc_chat WHERE id=%s", (t["id"],)
                        ).fetchone()["campaign"]
                    ):
                        break
                    m = claim(db, t["id"])
                    if (
                        m
                        or db.execute(
                            "SELECT 1 FROM arc_message WHERE state='waiting'"
                        ).fetchone()
                    ):
                        break
                    self.wait(1)
                if not m:
                    break
            transfer.send(channel, encode(dict(close=True)))

        self.driver.transport(job(self.image), "arc-transfer", self.cancel, run)

    def loop(self):
        while not self.cancel.is_set():
            try:
                with connect() as db:
                    if not db.execute(
                        "SELECT pg_try_advisory_lock(12401659) ok"
                    ).fetchone()["ok"]:
                        self.wait(2)
                        continue
                    while not self.cancel.is_set():
                        # On controller loss only a read of the original journal is safe.
                        old = db.execute(
                            """SELECT * FROM arc_message WHERE state IN ('starting','running','unknown') LIMIT 1"""
                        ).fetchone()
                        if old and old["state"] == "starting":
                            finish(db, old["request"])
                            continue
                        if old and old["state"] == "unknown":
                            self.wait(10)
                            continue
                        if (
                            old
                            and db.execute(
                                "SELECT now() < %s::timestamptz+interval '125 seconds' waiting",
                                (old["updated"],),
                            ).fetchone()["waiting"]
                        ):
                            self.wait(3)
                            continue
                        message = old or claim(db)
                        if not message:
                            self.wait(2)
                            continue
                        try:
                            self.work(db, message)
                        except Exception as exc:
                            LOG.warning(
                                "Chat delivery interrupted (%s)", type(exc).__name__
                            )
                            # No work is retried. A missing response gets one
                            # offline lookup once the previous Job has expired.
                            if old:
                                db.execute(
                                    """UPDATE arc_message SET state='unknown',answer='Chat usage unresolved. Research is independent.'
                                    WHERE request=%s AND state='running'""",
                                    (old["request"],),
                                )
                            else:
                                self.wait(1)
            except Exception as exc:
                LOG.warning("Chat worker unavailable (%s)", type(exc).__name__)
                self.wait(3)

    def close(self):
        self.cancel.set()
        self.wake.set()


def start(image):
    if not image or os.getenv("ARC_CHAT") != "1":
        return None
    chat.audience()
    tls = ssl.create_default_context(cafile=str(SERVICE / "ca.crt"))
    runtime = Runtime(tls, os.environ["ARC_INFERENCE_NAMESPACE"])
    service = Service(image, pairing.Driver(runtime))
    threading.Thread(target=service.loop, daemon=True).start()
    return service
