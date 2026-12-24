"""Explicit, offline projection of reviewed knowledge. No vault access during turns."""

import hashlib
import json
import os
from pathlib import Path
import stat
import uuid

from . import graph, knowledge
from .workspace import require


class MemoryNotes:
    def __init__(self):
        self.notes = {}

    def create(self, name, body):
        return self.notes.setdefault(name, body)

    def names(self):
        return list(self.notes)


class MarkdownNotes:
    """One private operator-selected directory. Never overwrite a local edit."""

    def __init__(self, folder):
        self.root = Path(folder)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(not self.root.is_symlink() and self.root.is_dir())

    def names(self):
        return [p.name for p in self.root.iterdir() if p.name != ".obsidian"]

    def create(self, name, body):
        require(Path(name).name == name)
        path = self.root / name
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as f:
                info = os.fstat(fd)
                require(
                    stat.S_ISREG(info.st_mode)
                    and info.st_nlink == 1
                    and info.st_size <= 65536
                )
                return f.read(65537).decode()
        with os.fdopen(fd, "wb") as f:
            f.write(body.encode())
        return body


def note(d):
    # Render untrusted prose as literal text, including Obsidian embed syntax.
    def literal(text):
        return "\n".join("    " + line for line in text.splitlines())

    ids = ", ".join(map(str, d["evidence_ids"])) or "None"
    links = (
        ", ".join(f"[[K{key}-r{rev}]]" for key, rev in d["dependencies"].items())
        or "None"
    )
    return (
        f"---\narc_claim: {d['id']}\narc_revision: {d['revision']}\narc_type: {d['type']}\n---\n"
        f"# K{d['id']} · revision {d['revision']}\n\nSnapshot only. Check ARC for current status.\n\n"
        f"## Subject\n\n{literal(d['subject'])}\n\n## Conditions\n\n{literal(d['conditions'])}\n\n"
        f"Evidence records · {ids}\n\nDependencies · {links}\n\n## Claim\n\n{literal(d['claim'])}\n"
    )


def project(db, c, backend, import_edits=False):
    live, base = knowledge.dashboard_scope(db, c)
    require("knowledge" in live)
    identity = json.dumps([c, live["repository"]], ensure_ascii=True)
    marker = ".arc-campaign"
    names = backend.names()
    require(not names or marker in names)
    require(backend.create(marker, identity) == identity)
    results = []
    before = knowledge.LIMIT
    while before:
        page = knowledge.search(
            db, c, dict(before=before, status="validated"), live, base
        )
        for item in page["items"]:
            d = knowledge.read(
                db, c, "knowledge.read", dict(id=item["id"]), live, base
            )["record"]
            if d["group"] != "current":
                continue
            name = f"K{d['id']}-r{d['revision']}.md"
            expected = note(d)
            actual = backend.create(name, expected)
            status = "snapshot" if actual == expected else "conflict"
            if import_edits and status == "conflict":
                prefix = expected.rsplit("## Claim\n\n", 1)[0] + "## Claim\n\n"
                if actual.startswith(prefix):
                    text = "\n".join(
                        line.removeprefix("    ")
                        for line in actual[len(prefix) :].splitlines()
                    ).strip()
                    if (
                        text
                        and text != d["claim"]
                        and len(text) <= 1600
                        and not d["pending"]
                    ):
                        args = {
                            k: d[k]
                            for k in (
                                "subject",
                                "conditions",
                                "type",
                                "evidence_ids",
                                "source",
                            )
                            if k in d
                        }
                        args.update(
                            target_id=d["id"],
                            expected_revision=d["revision"],
                            claim=text,
                            dependencies=list(map(int, d["dependencies"])),
                            reason="Operator submitted a Markdown edit",
                        )
                        request = str(
                            uuid.uuid5(
                                uuid.NAMESPACE_URL,
                                identity
                                + name
                                + hashlib.sha256(actual.encode()).hexdigest(),
                            )
                        )
                        graph.command(
                            db,
                            dict(
                                campaign=c,
                                action="knowledge.propose_update",
                                body=args["reason"],
                                args=args,
                                request=request,
                            ),
                            "markdown",
                        )
                        status = "proposed"
            results.append(dict(note=name, status=status))
        before = page["next_before"]
    known = {r["note"] for r in results}
    for name in sorted(set(names) - known - {marker}):
        results.append(dict(note=name, status="historical or unrecognised"))
    return results
