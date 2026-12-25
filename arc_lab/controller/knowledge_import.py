"""One reviewed snapshot per campaign and source. No inference or dispatch."""

import re
import subprocess
from argparse import Namespace

from psycopg.types.json import Jsonb

from . import graph, knowledge, live, repository
from .storage import audit, digest, encode


def history(db, name):
    rows = db.execute(
        """SELECT id,kind,title,left(body,1601) AS body,status FROM arc_node
           WHERE campaign=%s AND kind IN ('finding','hypothesis','question','decision',
           'report','constraint','measurement','evaluation','theory','heuristic')
           ORDER BY id DESC LIMIT 501""",
        (name,),
    ).fetchall()
    for row in rows:
        kind = row["kind"]
        if kind in ("measurement", "evaluation"):
            yield f"Historical {kind}", row["status"], dict(node=row["id"])
        else:
            yield row["title"] or kind, row["body"] or row["title"], dict(
                node=row["id"]
            )

    # Never copy the enclosing payload, worker transcript or receipt.
    for row in db.execute(
        """SELECT path,relation,ordinal,kind,
           CASE WHEN relation != 'loop_events' THEN record
                WHEN kind='decision' THEN record#>'{payload,decision}'
                ELSE record->'payload' END AS record FROM arc_history
           WHERE campaign=%s AND (relation='loop_events' AND kind IN ('decision','evidence')
           OR relation IN ('findings','hypotheses','decisions','conclusions'))
           ORDER BY path,relation,ordinal DESC LIMIT 501""",
        (name,),
    ):
        record = row.pop("record")
        fields = ("finding", "hypothesis", "conclusion", "summary")
        if row["relation"] == "loop_events" and row["kind"] == "decision":
            fields = ("choice", "rationale", "prediction")
        if not isinstance(record, dict):
            record = {}
        body = "\n".join(
            f"{key} — {record[key]}"
            for key in fields
            if isinstance(record.get(key), str) and record[key].strip()
        )
        yield "Historical " + row["kind"], body, row


def git_sources(row, args, project=None):
    name, repo = row["name"], row["repository"]
    count = 20 if args.commits is None else args.commits
    paths = sorted(set(args.path))
    if (
        not 0 <= count <= 100
        or len(paths) > 16
        or not all(p.endswith((".md", ".rst", ".txt")) for p in paths)
    ):
        raise ValueError("choose up to 16 text documents and 0–100 commits")
    if not (
        live.app_id(name, repo, project) if project else live.registration(name, repo)
    ):
        raise ValueError("register the campaign repository first")
    with repository.open_repository(name, repo, project) as checkout:
        pin = project["head"] if project else checkout.heads().get("refs/heads/main")
        if not pin:
            raise ValueError(
                "No commits yet. Start without history or add a commit first."
            )
        checkout.git(
            "fetch", "--no-tags", f"--depth={max(count,1)}", checkout.remote, pin
        )
        files = checkout._files(pin, paths) if paths else {}
        if set(files) != set(paths):
            raise ValueError("missing document")
        for path, body in files.items():
            for start in range(0, len(body), 1600):
                yield path, body[start : start + 1600], dict(
                    commit=pin, path=path, offset=start
                )
        if count:
            log = checkout.git(
                "log",
                "--first-parent",
                f"--max-count={count}",
                "--format=%H%x09%s",
                pin,
            )
            for line in log.decode().split("\n"):
                if line:
                    commit, subject = line.split("\t", 1)
                    yield "Git commit " + commit[:12], subject, dict(
                        commit=commit, head=pin
                    )


def onboarding(db, data, pin, project):
    """Use the same one-time record as the CLI, inside the create transaction."""
    scope = data["discovery"]
    count, paths = scope["commits"], scope["paths"]
    if (
        set(scope) != {"commits", "paths"}
        or type(count) is not int
        or not 0 <= count <= 50
        or not isinstance(paths, list)
        or len(paths) > 4
        or len(set(paths)) != len(paths)
        or not (count or paths)
        or any(not repository._path(p).endswith((".md", ".txt", ".rst")) for p in paths)
    ):
        raise ValueError("Choose up to four text documents and 0–50 commits.")
    preview = data["action"] == "preview-knowledge"
    token = None if preview else data["discovery_digest"]
    if not preview and (
        not isinstance(token, str) or not re.fullmatch("[a-f0-9]{64}", token)
    ):
        raise ValueError("Preview repository history before creating this campaign.")
    args = Namespace(
        name=data["name"], source="repository", commits=count, path=paths, apply=token
    )
    row = dict(
        name=args.name,
        repository=data["repository"].lower(),
        package=pin,
        desired="paused",
        source_digest=None,
    )
    inputs = git_sources(row, args, project)
    if project:
        scope = dict(scope, github_id=project["id"])
    try:
        return snapshot_import(db, args, row, inputs, scope)
    except (subprocess.SubprocessError, OSError, UnicodeError) as exc:
        raise ValueError(
            "Could not read repository history. Check the selected paths."
        ) from exc


def run(db, args):
    with db.transaction():
        return migrate(db, args)


def migrate(db, args):
    name, source = args.name, args.source
    if source not in ("history", "repository") or (
        source == "history" and (args.path or args.commits is not None)
    ):
        raise ValueError("select history or repository with optional Git inputs")
    row = db.execute(
        "SELECT name,repository,package,desired,source_digest FROM arc_campaign WHERE name=%s",
        (name,),
    ).fetchone()
    if not row:
        raise ValueError("unknown campaign")
    prior = db.execute(
        "SELECT digest,receipt FROM arc_knowledge_import WHERE campaign=%s AND source=%s",
        (name, source),
    ).fetchone()
    if prior:
        if args.apply is not None and prior["digest"] != args.apply:
            raise ValueError("source already imported")
        return prior["receipt"]

    if source == "history" and args.apply is not None:
        db.execute("SELECT name FROM arc_campaign WHERE name=%s FOR UPDATE", (name,))
    inputs = history(db, name) if source == "history" else git_sources(row, args)
    return snapshot_import(db, args, row, inputs)


def snapshot_import(db, args, row, inputs, scope=None):
    name, source = args.name, args.source
    items = []
    capped = set()
    seen = {}
    skipped = 0
    truncated = 0
    for title, body, ref in inputs:
        group = (
            "graph"
            if "node" in ref
            else "legacy" if "relation" in ref else "repository"
        )
        seen[group] = seen.get(group, 0) + 1
        if seen[group] > 500:
            capped.add(group)
            continue
        if not body.strip():
            skipped += 1
            continue
        truncated += int(len(body) > 1600 or len(title) > 300)
        items.append(dict(subject=title[:300], claim=body[:1600], origin=ref))
    if not items:
        raise ValueError("no eligible knowledge found")
    snapshot = dict(
        campaign=name,
        repository=row["repository"],
        package=row["package"],
        source=source,
        source_digest=row["source_digest"],
        capped=sorted(capped),
        skipped=skipped,
        truncated=truncated,
    )
    if scope is not None:
        if (
            capped
            or sum(len(i["claim"].encode()) for i in items) > 131072
            or any("\x00" in i["claim"] for i in items)
        ):
            raise ValueError("Choose a smaller scope of plain text, up to 128 KiB.")
        snapshot["scope"] = scope
    token = digest(encode(dict(snapshot, items=items)))
    if args.apply is None:
        return dict(snapshot, items=items, digest=token)
    if args.apply != token:
        raise ValueError("Repository or scope changed. Preview again.")
    # Avoid holding the campaign lock during remote Git reads.
    locked = db.execute(
        "SELECT name,repository,package,desired,source_digest FROM arc_campaign WHERE name=%s FOR UPDATE",
        (name,),
    ).fetchone()
    if (
        locked != row
        or row["desired"] != "paused"
        or db.execute(
            "SELECT 1 FROM arc_work WHERE campaign=%s AND state NOT IN ('finished','failed') LIMIT 1",
            (name,),
        ).fetchone()
    ):
        raise ValueError("pause and drain the campaign before importing")
    existing = db.execute(
        "SELECT digest,receipt FROM arc_knowledge_import WHERE campaign=%s AND source=%s",
        (name, source),
    ).fetchone()
    if existing:
        if existing["digest"] != token:
            raise ValueError("source already imported")
        return existing["receipt"]
    policy, base = knowledge.dashboard_scope(db, name)
    ids = []
    for item in items:
        ref = item["origin"]
        evidence = ref.get("node") or graph.node(
            db,
            name,
            "knowledge_source",
            item["subject"],
            item["claim"],
            author="import",
            metadata=dict(origin=ref, digest=token),
        )
        proposal = dict(
            subject=item["subject"],
            claim=item["claim"],
            type="assertion",
            conditions=f"Unverified {source} import at {ref.get('commit') or ('record '+str(evidence))}",
            evidence_ids=[evidence],
            reason="Review historical evidence before reuse",
        )
        key = knowledge.apply(
            db, name, "knowledge.propose_update", proposal, policy, base, "import"
        )
        graph.edge(db, name, key, evidence, "derived_from")
        ids.append(key)
    receipt = dict(snapshot, digest=token, claims=ids)
    db.execute(
        "INSERT INTO arc_knowledge_import(campaign,source,digest,receipt) VALUES (%s,%s,%s,%s)",
        (name, source, token, Jsonb(receipt)),
    )
    audit(
        db,
        "knowledge-import-" + token,
        name,
        "knowledge-import",
        "operator",
        "Reviewed historical leads",
        receipt,
    )
    return receipt
