"""One reviewed snapshot per campaign and source. No inference or dispatch."""

import re
import subprocess
from argparse import Namespace

from psycopg.types.json import Jsonb

from . import graph, knowledge, live, repository, repository_tools as tools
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
        tools.pin_tree(checkout, pin, max(count, 1))
        if not all(tools.eligible(p) for p in paths):
            raise ValueError("Document unavailable")
        files = checkout._files(pin, paths) if paths else {}
        if set(files) != set(paths) or not all(
            tools.safe(text) for text in files.values()
        ):
            raise ValueError("missing document")
        for path, body in files.items():
            for start in range(0, len(body), 1600):
                yield path, body[start : start + 1600], dict(
                    commit=pin, path=path, offset=start
                )
        for item in tools.history(checkout, pin, count):
            yield "Git commit " + item["commit"][:12], item["subject"], dict(
                commit=item["commit"], head=pin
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
        (
            "Automatic repository discovery"
            if scope and "inventory_digest" in scope
            else "Reviewed historical leads"
        ),
        receipt,
    )
    return receipt


def discover(db, row):
    """Record pinned facts only. File selection and interpretation belong to agents."""
    from . import chat_context
    from contextlib import ExitStack

    name = row["name"]
    with ExitStack() as stack:
        pin, view = chat_context.inspect(
            dict(
                binding=name,
                repository=row["repository"],
                revision=row["package"],
                project=row["github_project"],
                _stack=stack,
            ),
            "",
        )
        paths = sorted(view.files)
        docs = [p for p in paths if p.lower().endswith((".md", ".txt", ".rst"))]
        roots = sorted({p.split("/")[0] + "/" for p in paths if "/" in p})
        commits = view.commits
    scope = dict(
        entries=view.repo.tree_entries,
        files=len(paths),
        documents=len(docs),
        commits=len(commits),
        head=pin,
        inventory_digest=digest(encode(paths)),
        github_id=row["github_project"]["id"],
    )
    inputs = [
        (
            "Repository inventory",
            f"{len(paths)} eligible text paths, {len(docs)} documents and {len(commits)} recent commit subjects at {pin}. Use repository.list and repository.search to explore the approved scope.",
            dict(commit=pin),
        )
    ]
    for label, items in (("Directories", roots), ("Documentation", docs)):
        batch = []
        for path in items:
            if sum(len(p) + 1 for p in batch) + len(path) > 1500:
                inputs.append((label, "\n".join(batch), dict(commit=pin)))
                batch = []
            batch.append(path)
        if batch:
            inputs.append((label, "\n".join(batch), dict(commit=pin)))
    inputs.extend(
        (
            "Git commit " + c["commit"][:12],
            c["subject"],
            dict(commit=c["commit"], head=pin),
        )
        for c in commits
    )
    # Keep oversized catalogues addressable through paginated tools.
    if len(inputs) > 500 or sum(len(i[1].encode()) for i in inputs) > 131072:
        inputs = [inputs[0]] + [i for i in inputs if "head" in i[2]]
        scope["catalogue"] = "on demand"
    args = Namespace(name=name, source="repository", apply=None)
    expected = {
        k: row[k] for k in ("name", "repository", "package", "desired", "source_digest")
    }
    args.apply = snapshot_import(db, args, expected, inputs, scope)["digest"]
    with db.transaction():
        result = snapshot_import(db, args, expected, inputs, scope)
        db.execute(
            "UPDATE arc_campaign SET discovery_status='complete' WHERE name=%s", (name,)
        )
        return result


def worker(done):
    import logging
    from .storage import connect

    while not done.wait(2):
        try:
            with connect() as db:
                row = db.execute(
                    """SELECT * FROM arc_campaign WHERE discovery_status='pending'
                     AND desired='paused' ORDER BY updated LIMIT 1"""
                ).fetchone()
                if row:
                    try:
                        discover(db, row)
                    except Exception as exc:
                        logging.warning(
                            "Repository discovery failed (%s)", type(exc).__name__
                        )
                        db.execute(
                            "UPDATE arc_campaign SET discovery_status='failed' WHERE name=%s AND discovery_status='pending'",
                            (row["name"],),
                        )
        except Exception as exc:
            logging.warning("Discovery service unavailable (%s)", type(exc).__name__)


def commission(db, w):
    from . import evolution

    row = db.execute(
        """SELECT receipt FROM arc_knowledge_import WHERE campaign=%s
        AND source='repository' AND review_revision IS NULL FOR UPDATE""",
        (w["campaign"],),
    ).fetchone()
    if (
        row
        and row["receipt"]["claims"]
        and evolution.commission(
            db,
            w,
            "analist",
            row["receipt"]["claims"][0],
            "Review repository discovery",
            "Review imported leads via knowledge.search. Inspect relevant documents and history using repository tools. Consolidate supported findings with source IDs, revision and file paths. Identify gaps, withdraw unsupported leads and report limitations.",
        )
    ):
        db.execute(
            "UPDATE arc_knowledge_import SET review_revision=%s WHERE campaign=%s AND source='repository'",
            (w["spec"]["revision"], w["campaign"]),
        )
