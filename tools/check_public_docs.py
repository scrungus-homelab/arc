"""Compare public navigation and reference coverage with ARC's current entry points."""

from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "website"


class DashboardLabels(HTMLParser):
    """Read visible research tabs and disclosure headings in the dashboard shell."""

    def __init__(self):
        super().__init__()
        self.labels = []
        self.tag = None

    def handle_starttag(self, tag, attrs):
        if tag == "summary" or (tag == "button" and "data-tab" in dict(attrs)):
            self.tag = tag
            self.parts = []

    def handle_data(self, data):
        if self.tag:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if self.tag == tag:
            self.labels.append(" ".join("".join(self.parts).split()))
            self.tag = None


def audit():
    pages = {p.relative_to(SITE).with_suffix("").as_posix(): p.read_text()
             for p in SITE.rglob("*.mdx")}
    groups = json.loads((SITE / "docs.json").read_text())["navigation"]["groups"]
    nav = Counter(page for group in groups for page in group["pages"])
    errors = []
    for page in sorted(set(pages) | set(nav)):
        if page not in pages or nav[page] != 1:
            errors.append(f"{page}: expected one MDX page and one navigation entry")

    help_text = subprocess.check_output(
        [sys.executable, str(ROOT / "arc"), "--help"], cwd=ROOT, text=True
    )
    match = re.search(r"\{([a-z0-9,-]+)\}", help_text)
    if not match:
        raise ValueError("Could not read CLI commands from ./arc --help")
    commands = set(match[1].split(","))
    documented = set(re.findall(r"\./arc ([a-z][a-z0-9-]*)", pages.get("cli", "")))
    for name in sorted(commands ^ documented):
        errors.append(f"CLI reference: {name} missing from " +
                      ("cli.mdx" if name in commands else "./arc --help"))

    dashboard = DashboardLabels()
    dashboard.feed((ROOT / "frontend/index.html").read_text())
    if not dashboard.labels:
        errors.append("No dashboard labels found. Check the dashboard parser.")
    content = "\n".join(pages.values())
    for label in dashboard.labels:
        if label not in content:
            errors.append(f"Dashboard label missing from guides: {label}")
    print(f"{len(pages)} pages, {len(commands)} commands, {len(dashboard.labels)} dashboard labels")
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    audit()
