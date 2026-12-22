"""Offline fixture only. Execute known synthetic sources, never arbitrary patches."""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).parent
BASE = {"lookup.txt": "linear\n"}
TRIAL = {
    "lookup.txt": "binary\n",
    "bounds.py": (ROOT / "bounds.py").read_text(),
    "search.py": (ROOT / "search.py").read_text(),
}
REFINED = TRIAL | {"search.py": TRIAL["search.py"].replace("sorted(rows)", "rows")}


def workload(scale):
    for length in (0, 1, 7, 32, scale):
        rows = [2 * (i // 3) for i in range(length)]
        yield rows, [-1, 0, 1, length // 2, rows[-1] if rows else 0, length + 1]


def run(files, scale):
    # The driver lives outside the editable project. A source allowlist is
    # essential here because this offline test runs without Kubernetes.
    if files not in (BASE, TRIAL, REFINED):
        raise ValueError("unknown synthetic source")
    with tempfile.TemporaryDirectory() as directory:
        for path, content in files.items():
            Path(directory, path).write_text(content)
        result = subprocess.run(
            [sys.executable, "-ISB", str(Path(__file__).resolve()), str(scale)],
            cwd=directory,
            env={},
            capture_output=True,
            check=True,
            timeout=5,
        )
    return json.loads(result.stdout)


class Key(int):
    comparisons = 0

    def __lt__(self, other):
        Key.comparisons += 1
        return int.__lt__(self, other)

    def __eq__(self, other):
        Key.comparisons += 1
        return int.__eq__(self, other)


if __name__ == "__main__":
    if Path("lookup.txt").read_text().strip() == "linear":

        def lookup(rows, target):
            return target in rows

    else:
        sys.path.insert(0, str(Path.cwd()))
        from search import lookup

    start = time.process_time_ns()
    answers = []
    for values, targets in workload(int(sys.argv[1])):
        series = list(map(Key, values))
        answers.extend(lookup(series, target) for target in targets)
    cpu_ns = time.process_time_ns() - start
    print(json.dumps(dict(answers=answers, comparisons=Key.comparisons, cpu_ns=cpu_ns)))
