import unittest

from arc_lab.controller.tailnet import Destination, recheck, resolve


class Peers(unittest.TestCase):
    def setUp(self):
        self.peer = dict(
            ID="source",
            DNSName="data.example.ts.net.",
            InNetworkMap=True,
            TailscaleIPs=["fd7a:115c:a1e0::1234", "100.85.2.3"],
            AllowedIPs=["10.0.0.0/8"],
        )
        self.status = dict(BackendState="Running", Peer={"node": self.peer})

    def test_exact_peer(self):
        expected = Destination("source", "100.85.2.3", 5432)
        for name in ("100.85.2.3", "DATA.example.ts.net", "data.example.ts.net."):
            self.assertEqual(resolve(self.status, name, 5432), expected)
        self.assertEqual(resolve(self.status, "fd7a:115c:a1e0::1234", 9440).peer, "source")
        recheck(self.status, expected)
        self.peer["ID"] = "replacement"
        with self.assertRaises(PermissionError):
            recheck(self.status, expected)

    def test_unassigned_address_subnet_and_aliases(self):
        for host in (
            "100.85.2.4", "10.0.0.1", "100.100.100.100", "127.0.0.1", "::1",
            "169.254.169.254", "data.example.ts.net.evil", "data", "100.85.2.3:22",
            "fd7a:115c:a1e0::1234%eth0",
        ):
            with self.subTest(host=host), self.assertRaises((PermissionError, ValueError)):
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
