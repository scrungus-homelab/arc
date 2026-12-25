"""Bare Git operations. No checkout, hooks, submodules or product code on the controller."""

import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

BRANCH = "refs/heads/arc/research"
# A local ancestor for campaigns created before a repository has any refs.
EMPTY_BASE = "adfc8b0acd6ccb50c93cf1c47cf99786eab72414"
_EMPTY_COMMIT = b'tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904\nauthor ARC <arc@localhost> 0 +0000\ncommitter ARC <arc@localhost> 0 +0000\n\nARC empty starting point\n'


# Bound the full materialized tree before reading Git blobs into controller memory.
MAX_BYTES = 8 << 20
MAX_FILES = 4096


def _path(path):
    if (
        not isinstance(path, str)
        or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_./-]{0,199}", path)
        or path.count("/") >= 64
        or any(part.startswith(".") or not part for part in path.split("/"))
    ):
        raise ValueError("invalid editable path")
    return path


def _scope(paths):
    if not isinstance(paths, (list, tuple)) or not paths:
        raise ValueError("missing editable paths")
    if list(paths) == ["**"]:
        # Match any path that passes _path. Dot paths, including .arc and
        # .github, remain outside the editable tree.
        return set(), ("",)
    exact, prefixes = set(), set()
    for path in paths:
        if isinstance(path, str) and path.endswith("/"):
            prefixes.add(_path(path[:-1]) + "/")
        else:
            exact.add(_path(path))
    return exact, tuple(sorted(prefixes))


def _parents(path):
    while "/" in path:
        path = path.rsplit("/", 1)[0]
        yield path


def _check_tree(files, exact, prefixes):
    if not isinstance(files, dict) or len(files) > MAX_FILES:
        raise ValueError("invalid file map")
    total = 0
    for path, value in files.items():
        if _path(path) not in exact and not path.startswith(prefixes):
            raise ValueError("outside reviewed paths")
        if any(parent in files for parent in _parents(path)):
            raise ValueError("file and directory conflict")
        if not isinstance(value, str) or "\0" in value:
            raise ValueError("expected text")
        total += len(value.encode())
        if total > MAX_BYTES:
            raise ValueError("oversize source")


def validate_changes(files, changes, paths):
    """Apply a delta to the accepted snapshot, returning a fresh candidate map."""
    exact, prefixes = _scope(paths)
    _check_tree(files, exact, prefixes)
    if not isinstance(changes, dict) or len(changes) > 2 * MAX_FILES:
        raise ValueError("invalid changes")
    # Never replace a file with a directory (or vice versa) implicitly.
    if any(parent in changes for path in changes for parent in _parents(_path(path))):
        raise ValueError("conflicting change targets")
    candidate = files.copy()
    for path, value in changes.items():
        if value is None:
            if path not in files:
                raise ValueError("missing deletion target")
            del candidate[path]
        else:
            if value == files.get(path):
                raise ValueError("redundant change")
            candidate[path] = value
    _check_tree(candidate, exact, prefixes)
    return candidate


class Repository:
    def __init__(self, root, remote, env, *, empty_start=False, personal_base=None):
        self.personal_base = personal_base
        self.empty_start = empty_start
        self.root, self.remote, self.env = root, remote, env.copy()
        self.git("init", "--bare", "-q")

    deadline = None

    def git(self, *args, data=None):
        import time
        timeout = 45 if self.deadline is None else min(45, self.deadline - time.monotonic())
        if timeout <= 0:
            raise subprocess.TimeoutExpired("git", 0)
        return subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", *args],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            env=self.env,
            cwd=self.root,
            check=True,
        ).stdout

    def _empty_base(self):
        self.git("mktree", data=b"")
        oid = self.git("hash-object", "-w", "-t", "commit", "--stdin", data=_EMPTY_COMMIT)
        if oid.decode().strip() != EMPTY_BASE:
            raise ValueError("unexpected empty base")
        return EMPTY_BASE

    def _personal_refs(self):
        # The scheduler calls the upstream slot "main" even for another default branch.
        lines = self.git("ls-remote", "--symref", self.remote, "HEAD", BRANCH).decode().splitlines()
        refs = {}
        for line in lines:
            value, ref = line.split("\t")
            if value.startswith("ref: "):
                if value == "ref: " + BRANCH:
                    raise ValueError("research branch cannot be the upstream")
                continue
            refs[ref] = value
        return refs

    partial = False
    _prefetched = None

    def _fetch(self, depth, *refs):
        if self.personal_base and self.remote.startswith(("https://", "file://")):
            if not self.partial:
                self.git("remote", "add", "origin", self.remote)
                self.partial = True
            self.git(
                "fetch",
                "--no-tags",
                f"--depth={depth}",
                "--filter=blob:none",
                "origin",
                *refs,
            )
        else:
            self.git("fetch", "--no-tags", f"--depth={depth}", self.remote, *refs)

    def initial_tip(self, base):
        """Follow a clean default-branch fast forward before the first ARC push."""
        if not self.personal_base or self.empty_start:
            return base
        refs = self._personal_refs()
        head = refs.get("HEAD")
        if BRANCH in refs or not head or head == base:
            self.personal_base = base
            return base
        self._fetch(512, head)
        if self.git("merge-base", base, head).decode().strip() != base:
            raise ValueError("upstream history changed")
        if self.git("diff", "--no-renames", "--name-only", base, head, "--", ".arc/"):
            raise ValueError("upstream evaluator changed")
        self.personal_base = head
        return head

    def heads(self):
        if self.empty_start:
            refs = self.git("ls-remote", "--refs", self.remote).decode().splitlines()
            heads = {ref: sha for sha, ref in (line.split() for line in refs)}
            if not heads:
                return {BRANCH: EMPTY_BASE, "refs/heads/main": EMPTY_BASE}
            if BRANCH not in heads:
                raise ValueError("repository initialized outside ARC")
            return {BRANCH: heads[BRANCH], "refs/heads/main": heads.get("refs/heads/main", EMPTY_BASE)}

        if self.personal_base:
            refs = self._personal_refs()
            upstream = refs.get("HEAD")
            if not upstream:
                raise ValueError("missing default branch")
            if BRANCH not in refs and upstream != self.personal_base:
                raise ValueError("default branch moved before first publication")
            return {BRANCH: refs.get(BRANCH, upstream), "refs/heads/main": upstream}
        output = self.git("ls-remote", self.remote, "refs/heads/main", BRANCH)
        return {
            ref: sha
            for sha, ref in (line.split() for line in output.decode().splitlines())
        }

    def _files(self, base, paths):
        exact, prefixes = _scope(paths)
        project = prefixes == ("",)
        selected = [] if project else sorted(exact | {p[:-1] for p in prefixes})
        # ls-tree silently treats a child of a symlink or a blob as missing.
        # Check each ancestor explicitly before permitting creation below it.
        parents = {name for path in selected for name in _parents(path)}
        for depth in sorted({name.count("/") for name in parents}):
            level = sorted(name for name in parents if name.count("/") == depth)
            entries = self.git("ls-tree", "-z", base, "--", *level)
            if any(
                not row.startswith(b"040000 tree ")
                for row in entries.split(b"\0")
                if row
            ):
                raise ValueError("invalid editable parent")
        if self.partial:
            # Count before asking Git for sizes, which materializes missing blobs.
            tree = self.git("ls-tree", "-rz", base, "--", *selected)
            if tree.count(b"\0") > MAX_FILES:
                raise ValueError("Task exceeds the workspace file limit.")
            # Only request objects reachable from fetched commits, never from
            # a locally generated candidate tree.
            if tree and self.git("cat-file", "-t", base).strip() == b"commit":
                oids = {
                    entry.split(b"\t", 1)[0].split()[2]
                    for entry in tree.split(b"\0")
                    if entry.startswith(b"100644 blob ")
                }
                if self._prefetched is None:
                    self._prefetched = set()
                missing = oids - self._prefetched
                if missing:
                    self.git(
                        "fetch",
                        "--no-tags",
                        "--no-write-fetch-head",
                        "--filter=blob:none",
                        "--stdin",
                        "origin",
                        data=b"".join(oid + b"\n" for oid in sorted(missing)),
                    )
                    self._prefetched.update(missing)
        entries = self.git("ls-tree", "-rlz", base, "--", *selected)
        blobs = {}
        total = 0
        for row in entries.split(b"\0"):
            if not row:
                continue
            meta, name = row.split(b"\t", 1)
            mode, kind, oid, size = meta.split()
            try:
                path = _path(name.decode())
            except ValueError:
                if project:
                    continue
                raise
            if project and (mode != b"100644" or kind != b"blob"):
                continue
            if mode != b"100644" or kind != b"blob" or path in blobs:
                raise ValueError("invalid editable entry")
            if path not in exact and not path.startswith(prefixes):
                raise ValueError("reviewed path type mismatch")
            total += int(size)
            if total > MAX_BYTES or len(blobs) >= MAX_FILES:
                raise ValueError("oversize source")
            blobs[path] = (oid, int(size))
        files = {}
        if blobs:
            payload = b"".join(oid + b"\n" for oid, _ in blobs.values())
            data = self.git("cat-file", "--batch", data=payload)
            pos = 0
            for path, (oid, size) in blobs.items():
                header = oid + b" blob " + str(size).encode() + b"\n"
                if not data.startswith(header, pos):
                    raise ValueError("unexpected Git blob")
                pos += len(header)
                raw = data[pos : pos + size]
                pos += size + 1
                try:
                    if not project or b"\0" not in raw:
                        files[path] = raw.decode()
                except UnicodeDecodeError:
                    if not project:
                        raise
        _check_tree(files, exact, prefixes)
        return files

    def package_review(self, pin):
        """Compare the registered package to main without loading product files."""
        main = self.heads()["refs/heads/main"]
        if not all(re.fullmatch("[a-f0-9]{40}", sha) for sha in (main, pin)):
            raise ValueError("invalid package revision")
        if main == pin:
            return dict(
                package=pin, main=main, relation="same", paths=[], total=0, different=0
            )
        self.git(
            "fetch",
            "--no-tags",
            "--filter=blob:none",
            "--depth=512",
            self.remote,
            pin,
            main,
        )
        roots = self.git("merge-base", "--all", pin, main).decode().splitlines()
        if len(roots) != 1:
            raise ValueError("package ancestry unresolved")
        base = roots[0]
        relation = "ahead" if base == main else "behind" if base == pin else "diverged"

        def changed(left, right):
            return set(
                self.git(
                    "diff",
                    "--no-renames",
                    "-z",
                    "--name-only",
                    left,
                    right,
                    "--",
                    ".arc/",
                ).split(b"\0")[:-1]
            )

        different = changed(pin, main)
        incoming = different & changed(base, main)
        paths = [
            path.decode("utf-8", "replace")[:256] for path in sorted(incoming)[:30]
        ]
        return dict(
            package=pin,
            main=main,
            relation=relation,
            paths=paths,
            total=len(incoming),
            different=len(different),
        )

    def task_files(self, base, paths):
        """Resolve exact file targets against an immutable base, never expand folders."""
        if not paths or base == EMPTY_BASE and self.empty_start:
            return {}
        for path in paths:
            _path(path)
        self._fetch(1, base)
        rows = self.git("ls-tree", "-z", base, "--", *sorted(paths)).split(b"\0")
        if any(row and not row.startswith(b"100644 blob ") for row in rows):
            raise ValueError("Choose exact regular text file targets")
        return self._files(base, sorted(paths))

    def snapshot(self, base, paths, previous=None, *, checked=None):
        heads = self.heads()
        if heads.get(BRANCH) != base or not base:
            raise ValueError("research branch moved")
        main = heads["refs/heads/main"]
        # Bound the walk. An unresolved ancestry check requires manual review.
        if self.empty_start and main == EMPTY_BASE:
            self._empty_base()
            if base != EMPTY_BASE:
                self._fetch(512, base)
        else:
            self._fetch(
                20 if self.personal_base and base == main and not previous else 512,
                base,
                main,
            )
        roots = self.git("merge-base", "--all", main, base).decode().splitlines()
        if len(roots) != 1:
            raise ValueError("ambiguous integration base")
        integrated = roots[0]
        if previous:
            for key in ("observed", "reviewed", "integrated"):
                old = previous.get(key)
                if old and self.git("merge-base", old, main).decode().strip() != old:
                    raise ValueError("main history rewritten")
            if (
                self.git("merge-base", previous["integrated"], integrated)
                .decode()
                .strip()
                != previous["integrated"]
            ):
                raise ValueError("lost research ancestry")
        if checked is not None:
            # A portable grade depends only on checked files. Include upstream
            # deltas when they fit the existing integration protocol.
            selected = set(checked)
            if not selected or list(paths) != ["**"]:
                raise ValueError("invalid automatic workspace")
            if integrated != main:
                touched = self.git(
                    "diff", "--no-renames", "--name-only", "-z", integrated, main
                ).split(b"\0")[:-1]
                if len(touched) <= 32:
                    for raw in touched:
                        try:
                            selected.add(_path(raw.decode()))
                        except ValueError:
                            pass  # outside_scope below prevents integration
            paths = sorted(selected)
        files = self._files(base, paths)
        before = self._files(integrated, paths)
        incoming = self._files(main, paths)
        changed = sorted(
            k
            for k in incoming.keys() | before.keys()
            if incoming.get(k) != before.get(k)
        )
        conflicts = [
            k for k in changed if files.get(k) not in (before.get(k), incoming.get(k))
        ]
        package_changed = bool(
            self.git(
                "diff", "--no-renames", "--name-only", integrated, main, "--", ".arc/"
            )
        )
        if list(paths) == ["**"]:
            # Never include skipped or protected files in upstream excerpts.
            touched = self.git("diff", "--no-renames", "--name-only", "-z", integrated, main)
            outside = set(touched.split(b"\0")[:-1]) != {k.encode() for k in changed}
            diff = (self.git("diff", "--no-renames", "--no-ext-diff", "--no-textconv",
                             integrated, main, "--", *changed[:32]) if changed else b"")
        else:
            outside = bool(
                self.git(
                    "diff",
                    "--no-renames",
                    "--name-only",
                    integrated,
                    main,
                    "--",
                    ".",
                    *[":(exclude,literal)" + p.rstrip("/") for p in paths],
                )
            )
            diff = self.git(
                "diff",
                "--no-renames",
                "--no-ext-diff",
                "--no-textconv",
                integrated,
                main,
                "--",
                *paths,
            )
        reviewed = previous.get("reviewed") if previous else None
        return dict(
            base=base,
            main=main,
            files=files,
            integrated=integrated,
            reviewed=reviewed,
            pending=main != integrated,
            previous_action=previous.get("action") if previous else None,
            package_changed=package_changed,
            outside_scope=outside,
            conflicts=conflicts[:32],
            changed=changed[:32],
            targets={
                k: (
                    hashlib.sha256(incoming[k].encode()).hexdigest()
                    if k in incoming
                    else None
                )
                for k in changed[:32]
                if files.get(k) != incoming.get(k)
            },
            upstream=diff[:8192].decode(errors="replace"),
            truncated=len(diff) > 8192 or len(changed) > 32,
        )

    def commit(self, base, path, content, op, timestamp):
        return self.commit_changes(base, {path: content}, op, timestamp)

    def commit_changes(self, base, changes, operation, stamp, *, upstream=None):
        """Reconstruct a validated delta in a fresh index, without moving any ref.

        The caller must validate against campaign paths before grading and publication.
        A new repository instance is used for publication recovery.
        """
        if not isinstance(base, str) or not re.fullmatch("[0-9a-f]{40}", base):
            raise ValueError("invalid base")
        if not isinstance(changes, dict) or not changes or len(changes) > 2 * MAX_FILES:
            raise ValueError("invalid or empty changes")
        paths = sorted(_path(path) for path in changes)
        if self.empty_start and base == EMPTY_BASE:
            self._empty_base()
        else:
            self._fetch(1, base)
        parents = ["-p", base]
        if upstream:
            if not re.fullmatch("[0-9a-f]{40}", upstream) or upstream == base:
                raise ValueError("invalid upstream parent")
            self._fetch(1, upstream)
            parents.extend(["-p", upstream])
        original = self._files(base, paths)
        expected = validate_changes(original, changes, paths)
        self.git("read-tree", base)
        entries = []
        for path in paths:
            content = changes[path]
            if content is None:
                mode, oid = b"0", b"0" * 40
            else:
                mode = b"100644"
                oid = self.git(
                    "hash-object", "-w", "--stdin", data=content.encode()
                ).strip()
            entries.append(mode + b" " + oid + b"\t" + path.encode() + b"\0")
        self.git("update-index", "-z", "--index-info", data=b"".join(entries))
        # Partial clones intentionally omit unrelated blobs. Every edited
        # blob was written above and the exact tree delta is verified below.
        flags = ["--missing-ok"] if self.partial else []
        tree = self.git("write-tree", *flags).decode().strip()
        # Confirm Git did not drop a target or replace any unrelated index entry.
        delta = self.git(
            "diff-tree",
            "--no-commit-id",
            "--no-renames",
            "--name-only",
            "-r",
            "-z",
            base,
            tree,
        )
        if (
            set(delta.split(b"\0")[:-1]) != {path.encode() for path in paths}
            or self._files(tree, paths) != expected
        ):
            raise ValueError("candidate tree differs from graded changes")
        for prefix in ("GIT_AUTHOR_", "GIT_COMMITTER_"):
            self.env.update(
                {
                    prefix + "NAME": "ARC",
                    prefix + "EMAIL": "arc@localhost",
                    prefix + "DATE": stamp,
                }
            )
        return (
            self.git("commit-tree", tree, *parents, "-m", "ARC trial " + str(operation))
            .decode()
            .strip()
        )

    def publish(self, base, commit):
        if self.git("rev-parse", commit + "^").decode().strip() != base:
            raise ValueError("unexpected parent")
        expected = base
        if self.personal_base and not self.empty_start and base == self.personal_base:
            refs = self._personal_refs()
            if BRANCH not in refs:
                if refs.get("HEAD") != base:
                    raise ValueError("default branch moved before publication")
                expected = ""
        if self.empty_start and base == EMPTY_BASE:
            if self.git("ls-remote", "--refs", self.remote):
                raise ValueError("repository no longer empty")
            expected = ""
        self.git(
            "push",
            "--force-with-lease=" + BRANCH + ":" + expected,
            self.remote,
            commit + ":" + BRANCH,
        )
        return self.heads().get(BRANCH)


def app_transport():
    return os.getenv("ARC_GIT_STACK") == "owner" or os.getenv("ARC_PAIRING_REQUIRED") == "1" or os.getenv("ARC_PERSONAL_DISPATCH") == "1"


def app_id(name, repo, project=None):
    """A reviewed policy can narrow access, never redirect a campaign after a name change."""
    if not app_transport():
        return None
    binding = json.loads(os.getenv("ARC_GIT_PROJECTS", "{}")).get(name)
    if os.getenv("ARC_GIT_STACK")=="owner" and (not binding or project):
        return None
    if binding and binding["repository"] != repo:
        return None
    if project and (project["repository"].lower() != repo or
                    binding and project["id"] != binding["id"]):
        return None
    number = (binding or project or {}).get("id", "")
    if (re.fullmatch("[1-9][0-9]{0,18}", number)
            and re.fullmatch("owner|u[a-f0-9]{19}", os.getenv("ARC_GIT_STACK", ""))
            and os.getenv("ARC_GIT_CA") and len(os.getenv("ARC_UPSTREAM", "")) >= 32):
        return number
    return None


def app_connection(name, repo, project=None):
    number = app_id(name, repo, project)
    if not number:
        raise ValueError("GitHub App repository unavailable")
    scope = f"{os.environ['ARC_GIT_STACK']}/{number}/{repo}"
    key = hmac.digest(os.environ["ARC_UPSTREAM"].encode(), b"arc-git-read-v1", "sha256")
    auth = hmac.digest(key, scope.encode(), "sha256").hex()
    return "https://arc-git.arc-router.svc:9443/" + scope + ".git", "Bearer " + auth


def app_checkout(temp, name, repo, project):
    remote, auth = app_connection(name, repo, project)
    ca = Path(temp) / "git-ca.pem"
    ca.write_bytes(base64.b64decode(os.environ["ARC_GIT_CA"], validate=True))
    env = dict(PATH="/usr/bin:/bin", HOME=temp, GIT_CONFIG_NOSYSTEM="1",
               GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="https",
               GIT_SSL_CAINFO=str(ca), GIT_CONFIG_COUNT="3", GIT_CONFIG_KEY_2="http.postBuffer", GIT_CONFIG_VALUE_2="37748736",
               GIT_CONFIG_KEY_0="http.followRedirects", GIT_CONFIG_VALUE_0="false",
               GIT_CONFIG_KEY_1="http.extraHeader", GIT_CONFIG_VALUE_1="Authorization: " + auth)
    policy = json.loads(os.getenv("ARC_CAMPAIGNS", "{}")).get(name, {})
    if project and (policy.get("automatic") or (not policy and os.getenv("ARC_CHECKS_IMAGE"))):
        policy = dict(policy, base=project["head"] or EMPTY_BASE, package=project["head"] or EMPTY_BASE)
    empty = (os.getenv("ARC_PERSONAL_DISPATCH") == "1" and
             policy.get("package") == policy.get("base") == EMPTY_BASE)
    personal = policy.get("base") if os.getenv("ARC_PERSONAL_DISPATCH") == "1" else None
    return Repository(temp, remote, env, empty_start=empty, personal_base=personal)


@contextmanager
def open_repository(name, repo, project=None):
    if not re.fullmatch("[a-z][a-z0-9-]{0,62}", name) or not re.fullmatch(
        r"[a-zA-Z0-9_-]+/(?![.]{1,2}$)[a-zA-Z0-9._-]+", repo
    ):
        raise ValueError("invalid repository")
    if app_transport():
        with tempfile.TemporaryDirectory() as temp:
            yield app_checkout(temp, name, repo, project)
        return
    if project:
        raise ValueError("GitHub App transport required")
    mount = Path("/repos") / name
    with tempfile.TemporaryDirectory() as temp:
        key = Path(temp) / "key"
        key.write_bytes((mount / "id").read_bytes())
        key.chmod(0o600)
        env = dict(
            PATH="/usr/bin:/bin",
            HOME=temp,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_TERMINAL_PROMPT="0",
            GIT_ALLOW_PROTOCOL="ssh",
            GIT_SSH_COMMAND=f"ssh -F /dev/null -oBatchMode=yes -oConnectTimeout=8 "
            f"-oIdentitiesOnly=yes -oStrictHostKeyChecking=yes "
            f"-oUserKnownHostsFile={mount}/known_hosts -i {key}",
        )
        yield Repository(temp, "git@github.com:" + repo + ".git", env)


def publish_accepted(campaign, intent):
    """Send only the persisted candidate. Reconcile the remote tip on the next tick."""
    import http.client
    import ssl
    import time

    project = campaign["github_project"]
    number = app_id(campaign["name"], campaign["repository"], project)
    if not number or not os.getenv("ARC_CHECKS_IMAGE"):
        raise ValueError("personal publication unavailable")
    path = f"/{os.environ['ARC_GIT_STACK']}/{number}/{campaign['repository']}.git/accepted"
    body = json.dumps(dict(intent, owner=project["owner"], installation=project["installation"]),
                      sort_keys=True, separators=(",",":"),ensure_ascii=False).encode()
    key = hmac.digest(os.environ["ARC_UPSTREAM"].encode(), b"arc-git-read-v1", "sha256")
    stamp = str(int(time.time()))
    signature = hmac.digest(key,b"arc-accepted-v1:"+stamp.encode()+path.encode()+body,"sha256").hex()
    tls = ssl.create_default_context(cadata=base64.b64decode(os.environ["ARC_GIT_CA"]).decode())
    connection = http.client.HTTPSConnection("arc-git.arc-router.svc",9443,context=tls,timeout=45)
    try:
        connection.request("POST",path,body,{"Authorization": stamp+"."+signature})
        response = connection.getresponse()
        if response.status != 200 or response.read(41) != intent["commit"].encode():
            raise OSError("unconfirmed publication")
    except http.client.HTTPException as exc:
        raise OSError("publication interrupted") from exc
    finally:
        connection.close()
