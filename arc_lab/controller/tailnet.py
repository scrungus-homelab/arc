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
