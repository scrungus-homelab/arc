import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from arc_lab.controller import renew, session


class Renewal(unittest.TestCase):
    def test_read_only_protocol(self):
        script = """
import json,sys
def read():return json.loads(sys.stdin.readline())
assert read()['method']=='initialize'
print(json.dumps(dict(id=1,result={})),flush=True)
assert read()==dict(method='initialized')
assert read()==dict(id=2,method='account/read',params=dict(refreshToken=True))
print(json.dumps(dict(id=2,result=dict(account=dict(type='chatgpt',email='private')))),flush=True)
"""
        with subprocess.Popen(
            [sys.executable, "-c", script],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as proc:
            self.assertEqual(renew.account(proc), "account_detected")

    def test_no_replay_or_leak(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(session, "PROFILE", Path(tmp) / "private"),
            patch.dict(session.ENV, TMPDIR=tmp),
            patch.object(
                renew.subscription, "inspect", return_value="session_detected"
            ),
            patch.object(subprocess, "Popen", side_effect=OSError("private")) as launch,
        ):
            key = "a" * 64
            for _ in range(2):
                self.assertEqual(
                    json.loads(renew.report(key)),
                    dict(binding=key, status="unavailable"),
                )
            (Path(tmp) / "turns" / "pending").touch()
            self.assertEqual(renew.run("b" * 64), "blocked")
            launch.assert_called_once()
