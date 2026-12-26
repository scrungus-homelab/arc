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

    def test_catalog_protocol(self):
        script = """
import json,sys
def read():return json.loads(sys.stdin.readline())
assert read()['method']=='initialize'
print(json.dumps(dict(id=1,result={})),flush=True)
assert read()==dict(method='initialized')
for number,cursor in [(2,None),(3,"next")]:
    params=dict(includeHidden=False)
    if cursor: params.update(cursor=cursor)
    assert read()==dict(id=number,method='model/list',params=params)
    data=[dict(model="demo",displayName="private",isDefault=True,
             supportedReasoningEfforts=[dict(reasoningEffort="low",description="private"),
                 dict(reasoningEffort="unsupported"),dict(reasoningEffort="high")]),dict(model="hidden",hidden=True),
          dict(model="--flag"),dict(model="extra"+str(number))]
    print(json.dumps(dict(id=number,result=dict(data=data,nextCursor=None if cursor else "next"))),flush=True)
"""
        with subprocess.Popen(
            [sys.executable, "-c", script],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as proc:
            self.assertEqual(
                renew._read(proc, catalog=True),
                dict(
                    models=["demo", "extra2", "extra3"],
                    efforts={
                        "demo": ["low", "high"],
                        "subscription-default": ["low", "high"],
                    },
                ),
            )
        with patch.object(
            renew,
            "run",
            return_value=dict(
                models=["demo"],
                efforts={"demo": ["low", "medium"]},
            ),
        ):
            self.assertEqual(
                json.loads(renew.model_report("key")),
                dict(
                    binding="key", models=["demo"], efforts={"demo": ["low", "medium"]}
                ),
            )
        for result in ["login_required", dict(models=["a" * 64] * 64, efforts={})]:
            with patch.object(renew, "run", return_value=result):
                self.assertEqual(
                    json.loads(renew.model_report("key")),
                    dict(binding="key", models=[]),
                )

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
