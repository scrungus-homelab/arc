"""Bare Git operations. No checkout, hooks, submodules or product code on the controller."""

import os
import re
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

BRANCH = "refs/heads/arc/research"


class Repository:
    def __init__(self, root, remote, env):
        self.root, self.remote, self.env = root, remote, env
        self.git("init", "--bare", "-q")

    def git(self, *args, data=None):
        return subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", *args],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=45,
            env=self.env,
            cwd=self.root,
            check=True,
        ).stdout

    def heads(self):
        output = self.git("ls-remote", self.remote, "refs/heads/main", BRANCH)
        return {
            ref: sha
            for sha, ref in (line.split() for line in output.decode().splitlines())
        }

    def snapshot(self, base, paths):
        heads = self.heads()
        if heads.get(BRANCH) != base:
            raise ValueError("research branch moved")
        main = heads["refs/heads/main"]
        self.git("fetch", "--no-tags", "--depth=1", self.remote, base, main)
        files = {}
        for path in paths:
            if (
                not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_./-]{0,199}", path)
                or any(part.startswith(".") or not part for part in path.split("/"))
                or not self.git("ls-tree", base, "--", path).startswith(b"100644 blob ")
            ):
                raise ValueError("invalid editable path")
            if int(self.git("cat-file", "-s", base + ":" + path)) > 50000:
                raise ValueError("oversize source")
            files[path] = self.git("show", base + ":" + path).decode()
        diff = self.git(
            "diff", "--no-ext-diff", "--no-textconv", base, main, "--", *paths
        )
        return dict(
            base=base,
            main=main,
            files=files,
            upstream=diff[:8192].decode(errors="replace"),
            truncated=len(diff) > 8192,
        )

    def commit(self, base, path, content, op, timestamp):
        self.git("fetch", "--depth=1", "--no-tags", self.remote, base)
        self.git("read-tree", base)
        blob = (
            self.git("hash-object", "-w", "--stdin", data=content.encode())
            .decode()
            .strip()
        )
        self.git("update-index", "--cacheinfo", "100644", blob, path)
        tree = self.git("write-tree").decode().strip()
        for prefix in ("GIT_AUTHOR_", "GIT_COMMITTER_"):
            self.env.update(
                {
                    prefix + "NAME": "ARC",
                    prefix + "EMAIL": "arc@localhost",
                    prefix + "DATE": timestamp,
                }
            )
        return (
            self.git("commit-tree", tree, "-p", base, "-m", "ARC trial " + op)
            .decode()
            .strip()
        )

    def publish(self, base, commit):
        if self.git("rev-parse", commit + "^").decode().strip() != base:
            raise ValueError("unexpected parent")
        self.git(
            "push",
            "--force-with-lease=" + BRANCH + ":" + base,
            self.remote,
            commit + ":" + BRANCH,
        )
        return self.heads().get(BRANCH)


@contextmanager
def open_repository(name, repo):
    if not re.fullmatch("[a-z][a-z0-9-]{0,62}", name) or not re.fullmatch(
        r"[a-zA-Z0-9_-]+/[a-zA-Z0-9_-][a-zA-Z0-9._-]*", repo
    ):
        raise ValueError("invalid repository")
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
