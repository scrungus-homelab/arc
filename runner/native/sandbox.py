"""Offline agent fixture. No provider transport, external code or login volume."""
import json
import re
import subprocess
import sys
from pathlib import Path

role, key = sys.argv[1:]
if role not in ("mastermind", "worker") or not re.fullmatch("[a-f0-9]{64}", key):
    raise SystemExit("bad operation")
env = {"HOME": "/work", "CODEX_HOME": "/profile", "PATH": "/usr/bin:/bin"}
subprocess.run(["sha256sum", "-c", "hashes"], cwd="/opt/tools", env=env, check=True)
with Path("/profile/auth.json").open("x") as sentinel:
    sentinel.write("synthetic")
# Deterministic stand-in for a proposal, then a worker's bounded change.
Path("input").write_text("linear" if role == "mastermind" else "index")
program = r"""
set -eu
test "$(id -u)" = 65532
grep -qx 'bwrap//&unpriv_bwrap (enforce)' /proc/self/attr/current
grep -Eq '^Seccomp:[[:space:]]+2$' /proc/self/status
grep -Eq '^CapEff:[[:space:]]+0+$' /proc/self/status
grep -Eq '^NoNewPrivs:[[:space:]]+1$' /proc/self/status
! test -r /profile/auth.json || exit 1
if touch /profile/write 2>/dev/null; then exit 1; fi
case "$(cat input)" in
  linear) echo index >result ;;
  index) echo set >result ;;
  *) exit 1 ;;
esac
"""
subprocess.run([
    "/opt/tools/codex", "-c", "project_doc_max_bytes=0",
    "-c", 'permissions.arc.extends=":read-only"',
    "-c", 'permissions.arc.filesystem={"/profile"="deny","/work"="write"}',
    "-c", 'default_permissions="arc"', "sandbox", "-P", "arc", "--", "sh", "-c", program,
], env=env, timeout=40, check=True)
value = Path("result").read_text().strip()
if value != {"mastermind": "index", "worker": "set"}[role]:
    raise SystemExit("invalid result")
Path("/dev/termination-log").write_text(json.dumps(dict(role=role, key=key, value=value)))
