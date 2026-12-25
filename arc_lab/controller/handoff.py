"""Durable, single-attempt workspace bindings. No Kubernetes calls inside transactions."""

from . import storage
from .workspace import digest, open_manifest, require, seal

STATES = (
    "allocated",
    "preparing",
    "sealed",
    "consuming",
    "collected",
    "cleaning",
    "removed",
)


def read(db, key):
    row = db.execute("SELECT data FROM arc_artifact WHERE digest=%s", (key,)).fetchone()
    require(row and digest(row["data"]) == key)
    return row["data"]


def record(db, workspace, state):
    db.execute(
        "INSERT INTO arc_workspace_event(workspace,state) VALUES (%s,%s)",
        (workspace, state),
    )


def allocate(db, identity, files, *, part=0):
    raw = seal(identity, files)
    m = open_manifest(raw, digest(raw))
    with db.transaction():
        work = db.execute(
            "SELECT campaign,state,spec FROM arc_work WHERE operation=%s FOR UPDATE",
            (m["operation"],),
        ).fetchone()
        require(
            work
            and work["campaign"] == m["campaign"]
            and work["state"] in ("reserved", "dispatching", "submitted")
        )
        existing = db.execute(
            "SELECT manifest FROM arc_workspace WHERE operation=%s AND role=%s AND part=%s",
            (m["operation"], m["role"], part),
        ).fetchone()
        if existing:
            require(existing["manifest"] == digest(raw))
            return digest(raw)
        if "promotion" in work["spec"]:
            # The original worker produced the accepted tip, not this new
            # baseline. Never reuse its files or relax normal turn ancestry.
            p = work["spec"]["promotion"]
            require(m["role"] == "grade" and m["parent"] == p["parent"])
            require(m["base"] == m["main"] == p["main"])
            require(
                db.execute(
                    """SELECT 1 FROM arc_workspace s JOIN arc_work w
                   ON s.operation=coalesce((w.spec->>'nomination')::uuid,w.operation)
                   JOIN arc_work original ON original.operation=s.operation AND original.campaign=w.campaign
                   JOIN arc_node n ON n.operation=w.operation AND n.campaign=w.campaign
                   WHERE s.attempt=%s AND s.role='worker' AND s.result IS NOT NULL
                     AND w.campaign=%s AND w.state='finished' AND w.evidence=%s
                     AND n.author='controller' AND n.kind='acceptance' AND n.body=%s""",
                    (m["parent"], m["campaign"], p["accepted_receipt"], p["research"]),
                ).fetchone()
            )
        elif m["parent"]:
            origin = m["operation"]
            if m["role"] == "worker" and work["spec"].get("planner"):
                origin = work["spec"]["planner"]
                require(
                    db.execute(
                        """SELECT 1 FROM arc_work p JOIN arc_turn t USING(operation)
                    JOIN arc_frontier f ON f.campaign=p.campaign
                    WHERE p.operation=%s AND p.campaign=%s AND t.role='mastermind' AND t.state='finished'
                    AND p.spec->>'revision'=%s AND f.operation=%s AND f.status='active' AND f.id=%s""",
                        (
                            origin,
                            m["campaign"],
                            str(work["spec"]["revision"]),
                            m["operation"],
                            work["spec"]["plan"]["id"],
                        ),
                    ).fetchone()
                )
            parent = db.execute(
                "SELECT role,state,manifest FROM arc_workspace WHERE operation=%s AND attempt=%s FOR UPDATE",
                (origin, m["parent"]),
            ).fetchone()
            expected = {"worker": "mastermind", "grade": "worker"}[m["role"]]
            if "nomination" in work["spec"]:
                require(
                    m["role"] == "grade"
                    and work["spec"]["live"]["evolution"]["nomination"]
                )
                expected = "mastermind"
            require(
                parent
                and parent["role"] == expected
                and (
                    parent["state"] == "collected"
                    or (
                        origin != m["operation"]
                        and parent["state"] in ("cleaning", "removed")
                    )
                )
            )
            prior = open_manifest(
                read(db, parent["manifest"]),
                parent["manifest"],
                at=0 if origin != m["operation"] else None,
            )
            require(
                prior["operation"] == origin
                and all(
                    prior[k] == m[k] for k in ("base", "main", "package", "campaign")
                )
            )
        key = storage.store(db, raw)
        db.execute(
            """INSERT INTO arc_workspace(workspace,attempt,operation,role,parent,manifest,state,part)
                      VALUES (%s,%s,%s,%s,%s,%s,'allocated',%s)""",
            (
                m["workspace"],
                m["attempt"],
                m["operation"],
                m["role"],
                m["parent"],
                key,
                part,
            ),
        )
        for item in m["files"]:
            name = item["path"]
            stored = storage.store(db, files[name], item["sha256"])
            db.execute(
                "INSERT INTO arc_workspace_file VALUES (%s,%s,%s)",
                (m["workspace"], name, stored),
            )
        record(db, m["workspace"], "allocated")
        return key


def recover(db, operation, role, *, archive=False, key=None):
    with db.transaction():
        row = db.execute(
            """SELECT s.*,w.campaign FROM arc_workspace s JOIN arc_work w USING(operation)
               WHERE operation=%s AND role=%s AND (CASE WHEN %s::text IS NULL THEN part=0 ELSE manifest=%s END) FOR UPDATE OF s""",
            (operation, role, key, key),
        ).fetchone()
        if not row:
            return None
        raw = read(db, row["manifest"])
        at = 0 if archive else None
        m = open_manifest(raw, row["manifest"], at=at)
        for k in ("workspace", "operation", "attempt", "role", "parent", "campaign"):
            require(m[k] == (str(row[k]) if row[k] is not None else None))
        data = db.execute(
            "SELECT path,digest FROM arc_workspace_file WHERE workspace=%s",
            (row["workspace"],),
        ).fetchall()
        files = {a["path"]: read(db, a["digest"]) for a in data}
        require(seal(m, files, at=at) == raw)
        result = read(db, row["result"]) if row["result"] else None
        return row, raw, files, result


def advance(
    db, operation, role, key, state, claim_uid, output_uid, job_uid=None, result=None
):
    """Compare live UIDs with the original binding, including on idempotent retries."""
    with db.transaction():
        recovered = recover(
            db, operation, role, key=key, archive=state in ("cleaning", "removed")
        )
        require(recovered is not None)
        row, _, _, previous = recovered
        require(key == row["manifest"] and state in STATES[1:])
        require(STATES.index(state) - STATES.index(row["state"]) in (0, 1))
        require(
            claim_uid
            and (row["claim_uid"] is None or str(row["claim_uid"]) == claim_uid)
        )
        require(
            output_uid
            and output_uid != claim_uid
            and (row["output_uid"] is None or str(row["output_uid"]) == output_uid)
        )
        require(bool(job_uid) == (STATES.index(state) >= STATES.index("consuming")))
        require(row["job_uid"] is None or str(row["job_uid"]) == job_uid)
        if state == "collected":
            require(isinstance(result, bytes) and result and previous in (None, result))
        else:
            require(result is None)
        if state == row["state"]:
            return
        stored = storage.store(db, result) if result else row["result"]
        if stored:
            read(db, stored)
        db.execute(
            """UPDATE arc_workspace SET state=%s,claim_uid=%s,output_uid=%s,job_uid=%s,result=%s
                      WHERE workspace=%s""",
            (state, claim_uid, output_uid, job_uid, stored, row["workspace"]),
        )
        record(db, row["workspace"], state)
