import unittest
from unittest.mock import Mock, patch

import psycopg

from arc_lab.controller import server


class Startup(unittest.TestCase):
    @patch.object(server, "connect")
    def test_route_becomes_ready(self, connect):
        done = Mock()
        done.wait.return_value = False
        db = object()
        connect.side_effect = [psycopg.OperationalError(), db]
        self.assertIs(server.initial_connection(done), db)
        done.wait.assert_called_once_with(1)

    @patch.object(server, "connect", side_effect=psycopg.OperationalError)
    def test_stop_during_backoff(self, connect):
        done = Mock()
        done.wait.return_value = True
        self.assertIsNone(server.initial_connection(done))
        connect.assert_called_once()

    @patch.object(server, "connect", side_effect=psycopg.OperationalError)
    def test_persistent_failure(self, connect):
        done = Mock()
        done.wait.return_value = False
        with self.assertRaises(psycopg.OperationalError):
            server.initial_connection(done)
        self.assertEqual(connect.call_count, 5)
