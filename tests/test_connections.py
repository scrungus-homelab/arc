import os
import unittest
from unittest.mock import patch

from arc_lab.controller.connections import available, github_app


class Connections(unittest.TestCase):
    def test_filter(self):
        with patch.dict(os.environ, ARC_REPOSITORIES='{"old":"org/old","other":"org/used","new":"org/new","../bad":"org/private","absent":"org/missing"}'):
            rows = [{"name": "old", "repository": "Org/Used"}]
            self.assertEqual(available(rows, lambda n, r: n != "absent"),
                             [{"name": "new", "repository": "org/new"}])

    def test_invalid(self):
        with patch.dict(os.environ, ARC_REPOSITORIES="null", ARC_GITHUB_APP_SLUG="../bad"):
            self.assertEqual(available([], lambda *_: True), [])
            self.assertIsNone(github_app())
