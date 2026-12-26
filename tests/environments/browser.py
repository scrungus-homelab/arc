"""One isolated process environment per job, never one per browser interaction."""

import os
from pathlib import Path
import time

from runner.environment.builder import Archive, compose, probe
from runner.environment.provision import verify
from runner.environment.browser_check import LoopbackDenied, PREVIEW


def rehearse():
    tool = Archive(
        "obscura",
        "0.2.9",
        77413495,
        "df61532934e2272dc09ad7261036f05d69b5f6e202e6f3fb633bf2c04171d97f",
    )
    source = Path(os.environ["FIXTURES"]) / "obscura.tar.gz"
    started = time.monotonic()
    with compose(os.environ["BASE"], [(tool, source)]) as image:
        print("Cold build seconds", round(time.monotonic() - started, 2))
        print(probe(image, PREVIEW))
        # Report the stricter check independently and fail if unavailable.
        try:
            verify(image, tool)
        except LoopbackDenied:
            raise SystemExit(
                "Blocked: ARC Codex policy denies the local preview socket."
            ) from None


if __name__ == "__main__":
    rehearse()
