"""Offline admission probe for the trusted inference runtime. Never starts a turn."""

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

CLI_SHA = "fd23df981d9e8453e0ce40dd40017ea0d171bc46d78e47dde3ce793ee31d9d63"


def inspect(binary, profile):
    if any(os.environ.get(k) for k in ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL")):
        return "unsupported_provider_environment"
    try:
        with Path(binary).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != CLI_SHA:
                return "unapproved_cli"
        home = str(Path(profile).resolve(strict=True))
        status = subprocess.run(
            [str(binary), "-c", 'forced_login_method="chatgpt"', "login", "status"],
            timeout=15, cwd=home, stdin=subprocess.DEVNULL,
            env={"HOME": home, "CODEX_HOME": home, "PATH": "/usr/local/bin:/usr/bin:/bin"},
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "probe_unavailable"
    if status.returncode != 0:
        return "login_required"
    if not re.fullmatch(rb"Logged in (using|with) ChatGPT", status.stdout.strip(), re.I):
        return "unsupported_login"
    # Local status alone does not demonstrate renewal, transport or usage settlement.
    return "session_detected"


if __name__ == "__main__":
    result = inspect(os.environ["ARC_CODEX_BIN"], os.environ["CODEX_HOME"])
    print(json.dumps({"subscription": result}))
    raise SystemExit(0 if result == "session_detected" else 1)
