"""Resolve a single destination from trusted Tailscale status, never from model DNS."""

from dataclasses import dataclass
from ipaddress import ip_address, ip_network

TAIL4 = ip_network("100.64.0.0/10")
TAIL6 = ip_network("fd7a:115c:a1e0::/48")
SERVICE = {ip_address(s) for s in ("100.100.100.100", "fd7a:115c:a1e0::53")}


@dataclass(frozen=True)
class Destination:
    peer: str
    address: str
    port: int


def resolve(status, host, port):
    """Return an exact peer IP for the tailnet dialer. Visibility alone is not a grant."""
    if (
        status.get("BackendState") != "Running"
        or type(port) is not int
        or not 1 <= port <= 65535
        or not isinstance(host, str)
        or not host
        or not host.isascii()
        or "%" in host
    ):
        raise ValueError("Invalid tailnet destination or unavailable network")
    try:
        wanted = ip_address(host)
    except ValueError:
        wanted = None
    matches = {}
    for peer in status["Peer"].values():
        if not peer.get("ID") or not peer.get("InNetworkMap"):
            continue
        dns = peer.get("DNSName", "").removesuffix(".").lower()
        if wanted is None and (not dns or dns != host.removesuffix(".").lower()):
            continue
        for raw in peer.get("TailscaleIPs") or []:
            address = ip_address(raw)
            if address in SERVICE or not (address in TAIL4 or address in TAIL6):
                continue
            if wanted is None or wanted == address:
                matches.setdefault(peer["ID"], []).append(address)
    if len(matches) != 1:
        raise PermissionError("Destination is not a unique tailnet peer")
    peer, addresses = next(iter(matches.items()))
    address = min(addresses, key=lambda ip: (ip.version, int(ip)))
    return Destination(peer, str(address), port)


def recheck(status, destination):
    if resolve(status, destination.address, destination.port) != destination:
        raise PermissionError("Tailnet peer changed")


def host_status():
    """Read only on the homelab gateway. Never accept a peer map from a client."""
    import json
    import subprocess

    return json.loads(
        subprocess.check_output(
            ["tailscale", "status", "--json"], timeout=5, stderr=subprocess.DEVNULL
        )
    )


def dial(destination, *, timeout=10):
    """Use the Linux host's existing identity and never fall back to its LAN route."""
    import socket

    recheck(host_status(), destination)
    family = (
        socket.AF_INET6
        if ip_address(destination.address).version == 6
        else socket.AF_INET
    )
    stream = socket.socket(family, socket.SOCK_STREAM)
    try:
        stream.settimeout(timeout)
        stream.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, b"tailscale0\0")
        stream.connect((destination.address, destination.port))
        recheck(host_status(), destination)
        return stream
    except BaseException:
        stream.close()
        raise


def https(destination):
    """Keep verified TLS, SNI and the Host header on the peer's canonical DNS name."""
    from http.client import HTTPSConnection

    status = host_status()
    recheck(status, destination)
    peer = next(p for p in status["Peer"].values() if p["ID"] == destination.peer)
    name = peer.get("DNSName", "").removesuffix(".")
    if not name or resolve(status, name, destination.port).peer != destination.peer:
        raise PermissionError("Peer has no verified DNS name")

    class Pinned(HTTPSConnection):
        def connect(self):
            stream = dial(destination)
            try:
                self.sock = self._context.wrap_socket(stream, server_hostname=name)
            except BaseException:
                stream.close()
                raise

    return Pinned(name, destination.port, timeout=10)
