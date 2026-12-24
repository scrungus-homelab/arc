"""Include the offline router checks when Go and its modules are installed."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(os.getenv("ARC_TEST_ROUTER") == "1", "opt in with ARC_TEST_ROUTER=1")
class Router(unittest.TestCase):
    def test_loopback(self):
        self.assertTrue(shutil.which("go"))
        subprocess.run(["go", "test", "-count=1", "./..."], check=True,
                       cwd=Path(__file__).resolve().parents[1] / "router",
                       env=dict(os.environ, GOPROXY="off", ARC_TEST_HANDLER="1"))
