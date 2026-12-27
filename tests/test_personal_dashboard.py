"""Production code and templates must not reintroduce retired rollout switches."""

from pathlib import Path
import unittest


class ReleaseContract(unittest.TestCase):
    def test_no_retired_overrides(self):
        root = Path(__file__).resolve().parents[1]
        retired = (
            "ARC_WORKSPACE_TRANSPORT",
            '"ARC_CHAT"',
            "subscriptionDispatch",
            ".Values.campaigns",
            "campaignRecovery",
            "ARC_RECOVERY",
            "ARC_CAMPAIGNS",
            "ARC_PERSONAL_DISPATCH",
            "personalDispatch",
            "execution.automatic(",
            "execution.portable(",
            "ARC_PERSONAL_DASHBOARD",
            "personalDashboard",
            "arc-personal-dashboard",
            "failed or exceeded reservation",
        )
        for directory in ("arc_lab/controller", "deploy/stack", "frontend/src"):
            for path in (root / directory).rglob("*"):
                if path.suffix not in {
                    ".py",
                    ".yaml",
                    ".tpl",
                    ".yml",
                    ".js",
                    ".ts",
                    ".svelte",
                }:
                    continue
                for term in retired:
                    if (
                        term == "failed or exceeded reservation"
                        and path.name == "saved_plan.py"
                    ):
                        continue  # Only the historical evidence verifier needs the original text.
                    self.assertNotIn(term, path.read_text(), str(path))
