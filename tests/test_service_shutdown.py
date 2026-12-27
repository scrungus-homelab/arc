"""Exercise the stop path with synthetic services, without touching a live cluster."""
import os
import signal
import unittest
from pathlib import Path
from unittest.mock import patch

from arc_lab.controller import proxy
from provisioner import branches, observer


class Shutdown(unittest.TestCase):
    def setUp(self):
        self.addCleanup(signal.signal, signal.SIGTERM, signal.getsignal(signal.SIGTERM))
        self.addCleanup(os.umask, os.umask(0o077))

    def test_tunnel_stops_accepting_and_closes(self):
        with patch.object(proxy.socketserver, "ThreadingTCPServer") as factory:
            server = factory.return_value.__enter__.return_value
            server.handle_request.side_effect = lambda: signal.raise_signal(signal.SIGTERM)
            proxy.main()
            server.handle_request.assert_called_once()
            factory.return_value.__exit__.assert_called_once()

    def test_observer_finishes_poll(self):
        def poll(*_):
            signal.raise_signal(signal.SIGTERM)
            return {"planned": 0}

        with (
            patch.dict(os.environ, ARC_WRITE_STACKS="0"),
            patch.object(observer.sqlite3, "connect") as connect,
            patch.object(observer, "poll", side_effect=poll) as collect,
            patch.object(Path, "touch") as touch,
        ):
            observer.main()
            collect.assert_called_once()
            touch.assert_called_once()
            connect.return_value.close.assert_called_once()

    def test_inventory_finishes_reconciliation(self):
        def reconcile(*_):
            signal.raise_signal(signal.SIGTERM)

        with (
            patch.object(branches.sqlite3, "connect") as connect,
            patch.object(Path, "read_text", return_value="{}"),
            patch.object(branches, "Creator"),
            patch("provisioner.checkout.start"),
            patch("provisioner.git_reads.start"),
            patch.object(branches, "fresh_bindings", return_value={}),
            patch.object(branches, "reconcile", side_effect=reconcile) as sync,
            patch.object(branches, "refresh") as refresh,
        ):
            branches.main()
            sync.assert_called_once()
            refresh.assert_called_once()
            connect.return_value.close.assert_called_once()
