"""Recompute the public example from ARC's bundled synthetic evaluator."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from arc_lab.core import METHODS
from arc_lab.evaluator import measure
from arc_lab.profiles import catalog

profiles = catalog()
seed = profiles["lookup@1"]["seeds"][0]
lines = [
    "---",
    'title: "Compare CPU experiments"',
    'sidebarTitle: "Experiments"',
    'description: "Explore the available workloads and compare a scan with candidate methods."',
    "---",
    "",
    "## Available workloads",
    "",
]
questions = {
    "lookup": "Does each key occur in the list?",
    "count": "How many times does each key occur?",
    "signal": "What is the maximum value up to each stopping point?",
}
for name, profile in profiles.items():
    lines.append(f"- `{name}` — {questions[profile['task']]}")
lines.extend([
    "",
    "## A single lookup trial",
    "",
    f"These measurements come from the bundled evaluator on development seed {seed}. "
    "Each method gets the same queries. The index pays for building its table.",
    "",
    "| Method | Queries | Inspections | Wrong answers |",
    "| --- | ---: | ---: | ---: |",
])
for method in ("scan", *METHODS):
    row = measure("lookup", method, seed)
    lines.append(f"| `{method}` | {row['cases']} | {row['inspections']} | {row['errors']} |")
lines.extend([
    "",
    "The scan searches until it finds a match or runs out of rows. Memoization reuses "
    "results for repeated keys. The index reads every row once and then looks up each key.",
    "",
    "The constant method always reports absence. It inspects nothing, but every present "
    "key exposes a mistake. A full campaign checks multiple seeds before accepting a result.",
    "",
    "[Run the full experiment](/quickstart) or [inspect the evidence](/evidence).",
])
(ROOT / "website/experiments.mdx").write_text("\n".join(lines) + "\n", encoding="utf-8")
