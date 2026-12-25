"""Non-authoritative chat telemetry. Codex never waits for a dashboard write."""

import contextlib
import logging
import threading
import uuid

import psycopg
from psycopg.types.json import Jsonb

from .storage import connect, retry_conflicts

LOG = logging.getLogger(__name__)
_active = {}
_guard = threading.Lock()


def record(request, source):
    with _guard:
        stream = _active.get(str(request))
        if stream:
            stream.read(source)


class Stream:
    """One coalescing writer per active reply. Only final delivery owns the answer."""

    def __init__(self, request):
        self.key = str(request)
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.reads = []
        self.latest = None

    def read(self, source):
        with self.lock:
            self.reads.append(
                (uuid.uuid4(), self.key, Jsonb(source) if source else None)
            )

    def publish(self, partial, used, active):
        with self.lock:
            self.latest = (
                partial,
                used,
                active or bool(self.latest and self.latest[2]),
            )

    def flush(self, db):
        with self.lock:
            batch, latest = self.reads[:], self.latest
        if not batch and not latest:
            return
        with db.transaction():
            db.execute("SET LOCAL lock_timeout = '250ms'")
            if batch:
                with db.cursor() as cursor:
                    cursor.executemany(
                        """INSERT INTO arc_chat_read(event,request,source) VALUES (%s,%s,%s)
                        ON CONFLICT DO NOTHING""",
                        batch,
                    )
            if latest:
                partial, used, active = latest
                db.execute(
                    """UPDATE arc_message SET answer=coalesce(nullif(%s,''),answer),
                       observed_tokens=greatest(observed_tokens,%s),updated=clock_timestamp(),
                       progress_at=CASE WHEN %s THEN clock_timestamp() ELSE progress_at END
                       WHERE request=%s AND state='running' AND delivery IS NULL""",
                    (partial, used, active, self.key),
                )
        with self.lock:
            del self.reads[: len(batch)]
            if self.latest is latest:
                self.latest = None

    def run(self):
        failures = 0
        while True:
            try:
                with connect() as db:
                    while True:
                        stopping = self.done.wait(0.35)
                        retry_conflicts(lambda: self.flush(db))
                        failures = 0
                        if stopping:
                            return
            except psycopg.Error as exc:
                LOG.warning("Chat telemetry delayed (%s)", type(exc).__name__)
                failures += 1
                if self.done.wait(1) and failures >= 3:
                    return


@contextlib.contextmanager
def stream(request):
    writer = Stream(request)
    worker = threading.Thread(target=writer.run, daemon=True)
    with _guard:
        _active[writer.key] = writer
    worker.start()
    try:
        yield writer
    finally:
        with _guard:
            _active.pop(writer.key, None)
        writer.done.set()
        worker.join(timeout=1)
