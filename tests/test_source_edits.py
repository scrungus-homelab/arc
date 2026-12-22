import hashlib
import json
import subprocess
import sys
import unittest

from arc_lab import patch_executor, source_edits


class SourceEdits(unittest.TestCase):
    def setUp(self):
        source = "".join(f"[{i}]" for i in range(24))
        self.base = dict(path="example", source=source,
                         instructions=source_edits.PREFIX + "example).",
                         base_sha256=hashlib.sha256(source.encode()).hexdigest())
        self.edits = [dict(old=f"[{i}]", new=f"<{i}>") for i in range(24)]

    def test_large_disjoint_edit_set_on_both_executors(self):
        context = source_edits.packet(self.base)
        proposal = dict(path="example", edits=self.edits[::-1])
        expected = source_edits.apply(context, proposal)
        self.assertEqual(expected["source"], "".join(f"<{i}>" for i in range(24)))
        packet = json.dumps(dict(base=self.base, proposal=proposal))
        result = subprocess.check_output([sys.executable, "-I", "-B", "-c",
                                          patch_executor.PROGRAM, packet])
        self.assertEqual(json.loads(result), expected)

    def test_fail_closed(self):
        for edits, reason in [
            ([], "edit_count"),
            (self.edits + self.edits[:1], "overlapping_edits"),
            (self.edits + [dict(old="unknown", new="a")], "missing_anchor"),
            (self.edits * 100, "envelope_size"),
        ]:
            with self.assertRaisesRegex(source_edits.Rejected, reason):
                source_edits.apply(self.base, dict(path="example", edits=edits))
        with self.assertRaisesRegex(source_edits.Rejected, "outside_path"):
            source_edits.apply(self.base, dict(path="other", edits=self.edits))
