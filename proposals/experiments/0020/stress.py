"""Private 0018 receipts in, aggregate-friendly stress observations out. No model calls."""

import hashlib
import json
import subprocess
import sys
import uuid
from pathlib import Path

# Only this string and the verified public-fixture candidate enter the disposable container.
PROBE = """
import json, resource, sys
assert int(open('/sys/fs/cgroup/memory.max').read()) == 256 * 1024**2
mode, pattern = sys.argv[1:]
rows = [(3*i - 7, i ^ 431953) for i in range(1_000_000)]
index = Index(rows)
if mode == "release":
    del rows
def checkpoint(n):
    print(json.dumps([n, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss]), flush=True)
checkpoint(0)
def key(i):
    return 3_000_000+i if pattern == "tail" else 3*((i*7919)%1_000_000)-6
mixes = {"light": (95,4), "balanced": (60,25), "heavy": (30,40)}
reads, writes = mixes.get(pattern, (0,100))
inserted = deleted = 0
total = 1_000_000 if pattern in mixes else 400_000
for i in range(total):
    op = (i*37)%100
    if op < reads:
        j = 500_000 + (i*7919)%500_000
        assert index.get(3*j-7) == j ^ 431953
    elif op < reads + writes:
        k = key(inserted)
        if pattern not in mixes:
            assert index.get(k) is None
        index.put(k, inserted)
        if pattern not in mixes:
            assert index.get(k) == inserted
        inserted += 1
    else:
        k = 3*deleted-7
        index.delete(k)
        deleted += 1
    if (i+1)%50_000 == 0:
        checkpoint(i+1)
assert inserted == total * writes // 100
assert deleted == total * (100-reads-writes) // 100
for i in range(inserted):
    k = key(i)
    assert index.get(k) == i
    index.delete(k)
    assert index.get(k) is None
for i in range(1_000_000):
    assert index.get(3*i - 7) == (None if i < deleted else i ^ 431953)
if mode == 'retain':
    assert len(rows)==1_000_000
checkpoint("verified")
"""


def run(image, source, mode, pattern):
    name = "arc0020-" + uuid.uuid4().hex
    command = [
        "podman",
        "run",
        "--pull=never",
        "--name",
        name,
        "--network=none",
        "--read-only",
        "--cap-drop=all",
        "--security-opt=no-new-privileges",
        "--pids-limit=8",
        "--user=65532:65532",
        "--memory=256m",
        "--memory-swap=256m",
        "--timeout=30",
        "--entrypoint=python3",
        "-i",
        image,
        "-I",
        "-B",
        "-",
        mode,
        pattern,
    ]
    try:
        proc = subprocess.run(
            command,
            input=source + "\n" + PROBE,
            text=True,
            capture_output=True,
            check=False,
            timeout=60,
        )
        killed = subprocess.check_output(
            ["podman", "inspect", "--format", "{{.State.OOMKilled}}", name], text=True
        ).strip()
        readings = [json.loads(line) for line in proc.stdout.splitlines()]
        if proc.returncode == 137 and killed == "true" and readings:
            status = "oom"
        elif (
            proc.returncode == 0 and killed == "false" and readings[-1][0] == "verified"
        ):
            status = "complete"
        else:
            raise RuntimeError((proc.returncode, killed, proc.stderr[-300:]))
        return {"status": status, "checkpoints_kib": readings}
    finally:
        subprocess.run(
            ["podman", "rm", "--force", "--ignore", name],
            check=True,
            stdout=subprocess.DEVNULL,
        )


def candidates(results, receipts):
    found = {}
    for t in json.loads(results.read_text())["trials"]:
        if t["stage"] != "C":
            continue
        name = t["usage"][-1]["key"]
        if Path(name).name != name:
            raise ValueError("Invalid receipt key")
        source = json.loads((receipts / (name + ".receipt")).read_text())["value"][
            "changes"
        ]["index.py"]
        if hashlib.sha256(source.encode()).hexdigest() != t["sha256"]:
            raise ValueError("Candidate digest mismatch")
        found[name] = source
    if len(found) != 8:
        raise ValueError("Expected all eight C submissions")
    return found


if __name__ == "__main__":
    sources = candidates(Path(sys.argv[1]), Path(sys.argv[2]))
    for mode in ["retain", "release"]:
        for pattern in sys.argv[4:] or ["tail", "spread", "light", "balanced", "heavy"]:
            for name, source in sources.items():
                print(
                    json.dumps(
                        {
                            "key": name,
                            "mode": mode,
                            "pattern": pattern,
                            **run(sys.argv[3], source, mode, pattern),
                        }
                    ),
                    flush=True,
                )
