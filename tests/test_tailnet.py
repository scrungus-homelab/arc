import unittest

from arc_lab.controller.tailnet import Destination, recheck, resolve


class Peers(unittest.TestCase):
    def setUp(self):
        self.peer = {
            "ID": "source",
            "DNSName": "data.example.ts.net.",
            "InNetworkMap": True,
            "TailscaleIPs": ["fd7a:115c:a1e0::1234", "100.85.2.3"],
            "AllowedIPs": ["10.0.0.0/8"],
        }
        self.status = {"BackendState": "Running", "Peer": {"node": self.peer}}

    def test_exact_peer(self):
        expected = Destination("source", "100.85.2.3", 5432)
        for name in ("100.85.2.3", "DATA.example.ts.net", "data.example.ts.net."):
            self.assertEqual(resolve(self.status, name, 5432), expected)
        self.assertEqual(
            resolve(self.status, "fd7a:115c:a1e0::1234", 9440).peer, "source"
        )
        recheck(self.status, expected)
        self.peer["ID"] = "replacement"
        with self.assertRaises(PermissionError):
            recheck(self.status, expected)

    def test_unassigned_address_subnet_and_aliases(self):
        for host in (
            "100.85.2.4",
            "10.0.0.1",
            "100.100.100.100",
            "127.0.0.1",
            "::1",
            "169.254.169.254",
            "data.example.ts.net.evil",
            "data",
            "100.85.2.3:22",
            "fd7a:115c:a1e0::1234%eth0",
        ):
            with (
                self.subTest(host=host),
                self.assertRaises((PermissionError, ValueError)),
            ):
                resolve(self.status, host, 80)
        for port in (True, -1, 0, 65536, "5432"):
            with self.assertRaises(ValueError):
                resolve(self.status, "100.85.2.3", port)

    def test_missing_or_ambiguous_identity(self):
        self.status["Peer"]["duplicate"] = dict(self.peer, ID="other")
        with self.assertRaises(PermissionError):
            resolve(self.status, "100.85.2.3", 80)
        self.status["Peer"].clear()
        with self.assertRaises(PermissionError):
            resolve(self.status, "data.example.ts.net", 80)

    def test_no_fallback_if_device_binding_fails(self):
        import socket
        from unittest.mock import patch

        from arc_lab.controller import tailnet

        peer = resolve(self.status, "100.85.2.3", 5432)
        with (
            patch.object(tailnet, "host_status", return_value=self.status),
            patch.object(socket, "SO_BINDTODEVICE", 25, create=True),
            patch.object(socket, "socket") as factory,
        ):
            stream = factory.return_value
            stream.setsockopt.side_effect = OSError("no tailscale")
            with self.assertRaises(OSError):
                tailnet.dial(peer)
            stream.connect.assert_not_called()
            stream.close.assert_called_once()

    def test_recheck_before_returning_socket(self):
        import socket
        from unittest.mock import patch

        from arc_lab.controller import tailnet

        peer = resolve(self.status, "100.85.2.3", 5432)
        with (
            patch.object(
                tailnet,
                "host_status",
                side_effect=[self.status, dict(self.status, Peer={})],
            ),
            patch.object(socket, "SO_BINDTODEVICE", 25, create=True),
            patch.object(socket, "socket") as factory,
        ):
            with self.assertRaises(PermissionError):
                tailnet.dial(peer)
            stream = factory.return_value
            stream.setsockopt.assert_called_once_with(
                socket.SOL_SOCKET, 25, b"tailscale0\0"
            )
            stream.connect.assert_called_once_with(("100.85.2.3", 5432))
            stream.close.assert_called_once()

    def test_https_verifies_name_and_dials_only_selected_peer(self):
        from unittest.mock import patch

        from arc_lab.controller import tailnet

        expected = resolve(self.status, "100.85.2.3", 443)
        with patch.object(tailnet, "host_status", return_value=self.status):
            conn = tailnet.https(expected)
        self.assertTrue(conn._context.check_hostname)
        with (
            patch.object(tailnet, "dial") as dial,
            patch.object(conn._context, "wrap_socket") as tls,
        ):
            conn.connect()
            dial.assert_called_once_with(expected)
            tls.assert_called_once_with(
                dial.return_value, server_hostname="data.example.ts.net"
            )
            conn.close()
