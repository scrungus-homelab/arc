"""Export from a trusted reader into a scoped store without passing secrets to graders."""

from dataclasses import asdict, dataclass

from . import dataset, source_access


LIMIT = 2 * 1024 * 1024


@dataclass(frozen=True)
class Export:
    source: str
    reader: str
    selection: str
    snapshot: dataset.Snapshot


def capture(db, grant, status, root, reader, selection, *, limit):
    """The launcher supplies the reader and its pinned revision, never chat code."""
    values = source_access.reader_values(db, grant, status())
    source = dataset.identity(asdict(grant), reader.revision, reader.scope, selection)
    store = dataset.Dataset(root, grant.workspace, grant.campaign, source, limit=limit)

    def chunks():
        yield from reader.export(grant.destination, values, selection)
        # A revoked source must not become a published input after a slow read.
        source_access.reader_values(db, grant, status())

    snapshot = store.capture(chunks())
    return Export(source, reader.revision, selection, snapshot)


class PostgreSQL:
    """Example trusted driver. Expose only the configured schema and ordinary tables."""

    revision = "pg-copy-v1"

    def __init__(self, connect, schema):
        self.connect = connect
        self.schema = schema
        self.scope = schema

    def _prepare(self, conn):
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        conn.execute("SET LOCAL statement_timeout = '30s'")
        conn.execute("SET LOCAL lock_timeout = '2s'")
        conn.execute("SET LOCAL search_path = pg_catalog")
        conn.execute("SET LOCAL timezone = 'UTC'")
        conn.execute("SET LOCAL datestyle = 'ISO, YMD'")

    def _columns(self, conn, table):
        rows = conn.execute(
            """SELECT a.attname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
               JOIN pg_attribute a ON a.attrelid=c.oid
               WHERE n.nspname=%s AND c.relname=%s AND c.relkind='r'
               AND a.attnum>0 AND NOT a.attisdropped
               AND has_table_privilege(c.oid, 'SELECT') ORDER BY a.attnum LIMIT 257""",
            (self.schema, table),
        ).fetchall()
        if not rows or len(rows) > 256:
            raise ValueError("No readable table within the column limit")
        return [row[0] for row in rows]

    def inspect(self, destination, credentials):
        with self.connect(destination, credentials) as conn, conn.transaction():
            self._prepare(conn)
            names = conn.execute(
                """SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                   WHERE n.nspname=%s AND c.relkind='r' AND has_table_privilege(c.oid, 'SELECT')
                   ORDER BY c.relname LIMIT 33""",
                (self.schema,),
            ).fetchall()
            return {
                "tables": {name: self._columns(conn, name) for (name,) in names[:32]},
                "truncated": len(names) > 32,
            }

    def export(self, destination, credentials, selection):
        from psycopg import sql

        with self.connect(destination, credentials) as conn, conn.transaction():
            self._prepare(conn)
            columns = self._columns(conn, selection)
            query = sql.SQL(
                "COPY (SELECT {} FROM ONLY {} ORDER BY {}) TO STDOUT WITH (FORMAT csv, HEADER, ENCODING 'UTF8')"
            ).format(
                sql.SQL(", ").join(map(sql.Identifier, columns)),
                sql.Identifier(self.schema, selection),
                sql.SQL(", ").join(sql.Literal(i) for i in range(1, len(columns) + 1)),
            )
            with conn.cursor() as cursor, cursor.copy(query) as copy:
                for chunk in copy:
                    yield bytes(chunk)


class HTTPS:
    """Read a bounded HTTPS resource through an already verified, host-pinned transport."""

    revision = "https-get-v1"

    def __init__(self, connect, key):
        self.connect = connect
        self.key = key
        self.scope = key

    def _open(self, conn, credentials, method, path):
        from urllib.parse import urlsplit

        url = urlsplit(path)
        if (
            not path.startswith("/")
            or path.startswith("//")
            or url.netloc
            or url.scheme
            or url.fragment
            or "\\" in path
            or not path.isascii()
            or any(ord(c) < 33 or ord(c) == 127 for c in path)
        ):
            raise ValueError("Expected a path on the granted host")
        token = credentials[self.key]
        if not token.isascii() or not token.isprintable():
            raise ValueError("Invalid bearer credential")
        conn.request(
            method,
            path,
            headers={"Authorization": "Bearer " + token, "Accept-Encoding": "identity"},
        )
        reply = conn.getresponse()
        if (
            reply.status != 200
            or reply.getheader("Content-Encoding", "identity") != "identity"
        ):
            raise ValueError(
                "Expected a complete uncompressed response on the granted host"
            )
        return reply

    def inspect(self, destination, credentials, path="/"):
        from contextlib import closing

        with closing(self.connect(destination)) as conn:
            reply = self._open(conn, credentials, "HEAD", path)
            return {
                "content_type": reply.getheader("Content-Type", "")[:128],
                "length": reply.getheader("Content-Length"),
            }

    def export(self, destination, credentials, selection):
        from contextlib import closing

        with closing(self.connect(destination)) as conn:
            reply = self._open(conn, credentials, "GET", selection)
            remaining = reply.getheader("Content-Length")
            if remaining is None or reply.getheader("Transfer-Encoding"):
                raise ValueError("Need a known dataset length")
            remaining = int(remaining)
            if remaining <= 0:
                raise ValueError("Expected a nonempty export")
            while remaining:
                data = reply.read(min(remaining, 65536))
                if not data:
                    raise ValueError("Truncated dataset")
                remaining -= len(data)
                yield data
