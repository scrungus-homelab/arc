import base64
import json
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import test_live_controller as live

from arc_lab.controller import mounted, transfer
from arc_lab.controller import workspace as ws


def uid():
    return str(uuid.uuid4())


class Cluster:
    def __init__(self):
        self.workspace = self
        self.sent = {}
        self.ids = {}
        self.requests = {}
        self.results = {}
        self.corrupt = False
        self.lost = True

    def claims(self, row, create):
        key = row["manifest"]
        if create:
            self.ids.setdefault(key, (uid(), uid()))
        return self.ids[key]

    def prepare(self, row, raw, files):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(transfer, "ROOT", Path(d)),
            patch.object(mounted, "INPUT", Path(d)),
        ):
            transfer.prepare(
                transfer.packet(raw, files), str(row["workspace"]), row["manifest"]
            )
            req = mounted.read(row["manifest"], (row["role"],))
            artifact = Path(d) / "tree/artifacts/sample.bin"
            if row["role"] == "worker":
                ws.require(artifact.read_bytes() == bytes(range(256)))
            else:
                ws.require(not artifact.exists())
            self.requests[row["manifest"]] = req
        return True

    def dispatch(self, body):
        key = body["metadata"]["annotations"]["arc.io/spec"]
        assert key not in self.sent
        self.sent[key] = uid()
        if self.lost:
            self.lost = False
            raise OSError("connection dropped after Job creation")
        return self.sent[key]

    def observe(self, body, original):
        key = body["metadata"]["annotations"]["arc.io/spec"]
        request = self.requests[key]
        assert original in (None, self.sent[key])
        assert body["spec"]["template"]["spec"]["containers"][0]["args"] == [
            "mounted-v1",
            key,
        ]
        assert "linear" not in json.dumps(body)
        legacy = {
            "spec": {
                "template": {
                    "spec": {
                        "containers": [{"args": [base64.b64encode(ws.encode(request))]}]
                    }
                }
            }
        }
        _, _, record = live.Jobs().observe(legacy, self.sent[key])
        if "seed_batch" in request:
            record.update(
                verdict="measured",
                evidence=dict(
                    seed_batch=request["seed_batch"],
                    measurements=[
                        dict(seed=i, value=1) for i in request["seed_batch"]["seeds"]
                    ],
                ),
            )
        if request["role"] == "worker":
            record["value"]["actions"] = [
                dict(kind="cite_artifact", name=n)
                for n in ("sample.bin", "../request.json", "missing.bin")
            ]
        if request["role"] == "mastermind":
            record["attachments"] = {
                "sample.bin": base64.b64encode(bytes(range(256))).decode()
            }
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(mounted, "OUTPUT", Path(d)),
        ):
            receipt = mounted.write(key, record)
            self.results[key] = (Path(d) / "result").read_bytes()
        return "completed", self.sent[key], json.loads(receipt)

    def acknowledge(self, row):
        pass

    def collect(self, row):
        data = self.results[row["manifest"]]
        return data + b"!" if self.corrupt else data


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "disposable PostgreSQL required"
)
class Mounted(unittest.TestCase):
    connection = live.Research.connection
    change = live.Research.change
    work = live.Research.work

    def setUp(self):
        live.Research.setUp(self)
        os.environ["ARC_WORKSPACE_TRANSPORT"] = "mounted-v1"
        self.p["transport"] = "mounted-v1"
        os.environ["ARC_CAMPAIGNS"] = json.dumps({"demo": self.p})
        self.change("pause", revision=2)
        self.change("approve", revision=3)
        self.runtime = self.jobs.live.agent = self.jobs.live.evaluator = Cluster()

    def test_resume_seed_batches(self):
        from arc_lab.controller import capacity, storage

        self.change("pause", revision=4)
        self.p.update(
            resources=dict(gpu_count=1, deadline=240, vram_mib=512),
            seed_batches=[[7, 42], [97]],
        )
        self.jobs.live.gpu = self.runtime
        self.runtime.observation = ("complete", None)
        with (
            patch.dict(
                os.environ,
                ARC_CAMPAIGNS=json.dumps({"demo": self.p}),
                ARC_GRM_ENABLED="1",
            ),
            patch("arc_lab.controller.resources.check_quota"),
        ):
            self.change("approve", revision=5)
            for _ in range(32):
                self.leader.tick()
                if self.db.execute(
                    "select 1 from arc_workspace where part=2"
                ).fetchone():
                    break
            self.assertTrue(
                self.db.execute("select 1 from arc_workspace where part=2").fetchone()
            )
            self.assertEqual(len(self.runtime.sent), 3)
            self.db.close()
            self.db = self.connection()
            storage.migrate(self.db)
            self.leader = self.control.Coordinator(self.db, "B", self.jobs)
            for _ in range(15):
                self.leader.tick()
            self.assertEqual(self.work()["state"], "finished")
            self.assertEqual(len(self.runtime.sent), 4)
            self.assertEqual(self.git("show", "arc/research:lookup.txt"), "linear")
            self.assertEqual(self.control.campaigns(self.db)[0]["spent"], 6)
            result = self.db.execute("select result from arc_review").fetchone()[
                "result"
            ]
            self.assertEqual(result["verdict"], "measured")
            parts = result["evidence"]["batches"]
            self.assertEqual(
                [part["evidence"]["seed_batch"]["seeds"] for part in parts],
                self.p["seed_batches"],
            )
            self.assertEqual(len({part["job_uid"] for part in parts}), 2)
            self.assertEqual({item["part"] for item in capacity.gpu(self.db)}, {1, 2})

    def gpu_run(self, terminal):
        from arc_lab.controller import capacity

        self.change("pause", revision=4)
        self.p["resources"] = dict(gpu_count=1, deadline=120, vram_mib=512)
        self.jobs.live.gpu = self.runtime
        self.runtime.lost = False
        original = self.runtime.observe
        phases = iter(["queued", "running", "draining", terminal])

        def observe(body, uid):
            if body["metadata"].get("namespace") != "gpu-batch":
                return original(body, uid)
            self.assertTrue(body["spec"]["suspend"])
            phase = next(phases)
            key = body["metadata"]["annotations"]["arc.io/spec"]
            self.assertEqual(uid, self.runtime.sent[key])
            self.runtime.observation = (
                phase,
                "DeadlineExceeded" if phase == "failed" else None,
            )
            if phase == "complete":
                return original(body, uid)
            return ("unknown" if phase == "failed" else "submitted"), uid, None

        self.runtime.observe = observe
        with (
            patch.dict(
                os.environ,
                ARC_CAMPAIGNS=json.dumps({"demo": self.p}),
                ARC_GRM_ENABLED="1",
            ),
            patch("arc_lab.controller.resources.check_quota"),
        ):
            self.change("approve", revision=5)
            restarted = False
            for _ in range(40):
                self.leader.tick()
                if not restarted and capacity.gpu(self.db):
                    self.assertEqual(capacity.gpu(self.db)[0]["phase"], "queued")
                    self.db.close()
                    self.db = self.connection()
                    self.leader = self.control.Coordinator(
                        self.db, "replacement", self.jobs
                    )
                    restarted = True
            self.assertTrue(restarted)
            self.assertEqual(len(self.runtime.sent), 3)
            history = self.db.execute(
                "select phase,job_uid from arc_gpu_event order by observed"
            ).fetchall()
            self.assertEqual(
                [r["phase"] for r in history],
                ["queued", "running", "draining", terminal],
            )
            self.assertEqual(len({r["job_uid"] for r in history}), 1)
            self.assertEqual(self.control.campaigns(self.db)[0]["spent"], 6)
            return capacity.gpu(self.db)[0]

    def test_gpu_restart_while_queued(self):
        result = self.gpu_run("complete")
        self.assertEqual(self.work()["state"], "finished")
        self.assertEqual(result["receipt"], self.work()["evidence"])
        self.assertIsNotNone(result["wait_seconds"])

    def test_gpu_deadline_after_restart(self):
        result = self.gpu_run("failed")
        self.assertEqual(result["reason"], "DeadlineExceeded")
        self.assertIsNone(result["receipt"])
        self.assertEqual(self.git("show", "arc/research:lookup.txt"), "linear")

    def test_recover(self):
        for i in range(25):
            self.leader.tick()
            if self.runtime.sent:
                break
        self.assertEqual(len(self.runtime.sent), 1)
        self.db.close()
        self.db = self.connection()
        self.leader = self.control.Coordinator(self.db, "new", self.jobs)
        for _ in range(20):
            self.leader.tick()
        self.assertEqual(self.work()["state"], "finished")
        self.assertEqual(self.git("show", "arc/research:lookup.txt"), "indexed")
        self.assertEqual(len(self.runtime.sent), 3)
        self.assertEqual(self.control.campaigns(self.db)[0]["spent"], 6)

    def test_collected_before_upgrade_uses_original_prompt(self):
        from arc_lab.controller import dispatch

        original = dispatch.poll

        def interrupt(*args, **kwargs):
            outcome = original(*args, **kwargs)
            if outcome and outcome[0] == "completed":
                raise OSError("lost after durable collection")
            return outcome

        with patch.object(dispatch, "poll", interrupt):
            for _ in range(14):
                self.leader.tick()
                if self.db.execute(
                    "SELECT 1 FROM arc_workspace WHERE state='collected'"
                ).fetchone():
                    break
        self.change("pause", revision=4)
        self.db.close()
        self.db = self.connection()
        self.leader = self.control.Coordinator(self.db, "B", self.jobs)
        with (
            patch(
                "arc_lab.controller.live.packet",
                side_effect=AssertionError("prompt rebuilt"),
            ),
            patch("time.time", return_value=2**40),
        ):
            for _ in range(3):
                self.leader.tick()
        row = self.control.campaigns(self.db)[0]
        self.assertEqual(
            (row["desired"], row["spent"], row["unknowns"]), ("paused", 3, 0)
        )
        self.assertEqual(len(self.runtime.sent), 1)

    def test_citations(self):
        from arc_lab.controller import graph

        for _ in range(25):
            self.leader.tick()
        nodes = self.db.execute(
            "SELECT kind,id FROM arc_node WHERE kind IN ('citation','report')"
        ).fetchall()
        refs = [
            graph.public_artifact(self.db, "demo", r["id"])
            for r in nodes
            if r["kind"] == "citation"
        ]
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0]["sha256"], ws.digest(bytes(range(256))))
        self.assertEqual(refs[0]["size"], 256)
        report = next(r["id"] for r in nodes if r["kind"] == "report")
        with self.assertRaises(ValueError):
            graph.public_artifact(self.db, "demo", report)

    def test_lost_integrity(self):
        self.runtime.corrupt = True
        for _ in range(20):
            self.leader.tick()
        self.assertEqual(self.work()["state"], "unknown")
        self.assertEqual(len(self.runtime.sent), 1)
        self.assertEqual(self.git("rev-parse", "arc/research"), self.tip)

    def test_retire_only_verified_expired_claims(self):
        from unittest.mock import Mock

        from arc_lab.controller import retention as r

        for _ in range(20):
            self.leader.tick()
        row, *others = r.candidates(self.db)
        self.assertEqual(len(others), 2)
        io = Mock()
        io.claims.return_value = (str(row["claim_uid"]), str(row["output_uid"]))
        self.assertEqual(r.disposition(self.db, row, io), "retained")
        with patch("time.time", return_value=2**40):
            io.busy.return_value = True
            self.assertEqual(r.disposition(self.db, row, io), "in-use")
            io.busy.return_value = False
            io.api.side_effect = [
                dict(metadata=dict(uid=str(row["claim_uid"]), resourceVersion="1")),
                None,
                OSError("lost"),
            ]
            with self.assertRaises(OSError):
                r.retire(self.db, row, io)
            row = r.candidates(self.db)[0]
            self.assertEqual(row["state"], "cleaning")
            io.api.side_effect = [None, dict(metadata=dict(uid=uid()))]
            with self.assertRaises(ValueError):
                r.retire(self.db, row, io)
            io.api.side_effect = [None, None]
            r.retire(self.db, row, io)
        self.assertEqual(len(r.candidates(self.db)), 2)
        self.assertTrue(any(x["category"] == "result" for x in r.report(self.db)))
