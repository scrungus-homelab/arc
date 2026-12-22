"""Fixed proposal refs shared by trusted publication paths."""

import re

MAIN = "refs/heads/main"
RESEARCH = "refs/heads/arc/research"


def branch(tip):
    if not re.fullmatch(r"[a-f0-9]{40}", tip):
        raise ValueError("expected immutable candidate")
    return "arc/proposal-" + tip


def inspect(git, remote, main, tip):
    """Observe all three bindings in one remote advertisement."""
    snapshot = "refs/heads/" + branch(tip)
    refs = git("ls-remote", "--refs", remote, MAIN, RESEARCH, snapshot)
    found = {
        ref: sha for sha, ref in (line.split() for line in refs.decode().splitlines())
    }
    if found.get(MAIN) != main or found.get(RESEARCH) != tip or main == tip:
        raise ValueError("stale proposal references")
    if snapshot in found and found[snapshot] != tip:
        raise ValueError("proposal branch changed independently")
    return snapshot in found


def freeze(git, remote, main, tip):
    """Create once. A concurrent change can never be overwritten."""
    snapshot = "refs/heads/" + branch(tip)
    if not inspect(git, remote, main, tip):
        git(
            "push", "--force-with-lease=" + snapshot + ":", remote, tip + ":" + snapshot
        )
    if not inspect(git, remote, main, tip):
        raise ValueError("proposal ref unavailable")
    return branch(tip)
