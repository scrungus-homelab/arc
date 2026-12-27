"""One disposable command in a sealed campaign image. No host mounts or host ports."""

from contextlib import contextmanager
import base64
import ipaddress
import json
import os
import re
import select
import subprocess
import time
import uuid

from .service import HEX, REPO, receipt, run

POOLS = [ipaddress.ip_network(x) for x in ("100.64.0.0/10", "fd7a:115c:a1e0::/48")]
NETWORK = (
    "pasta:-i,tailscale0,--outbound-if4,tailscale0,--outbound-if6,tailscale0,"
    "--no-map-gw,--no-dhcp,--no-dhcpv6,--no-ra,-I,tap0,-t,none,-u,none,-T,none,-U,none"
)
# No command, endpoint or credential in the process arguments or Podman metadata.
EXEC = """
import json,os,sys
p=json.load(sys.stdin)
from pathlib import Path
os.mkdir('/tmp/project',0o700)
os.chdir('/tmp/project')
for path, text in p.get('files',{}).items():
    f=Path(path)
    if f.is_absolute() or '..' in f.parts:
        sys.exit(2)
    f.parent.mkdir(parents=True,exist_ok=True)
    with f.open('x') as out:
        out.write(text)
os.execve('/bin/sh',['sh','-c',p['script']],dict(
    HOME='/tmp',LANG='C.UTF-8',PATH='/usr/local/bin:/usr/bin:/bin'
) | p['environment'])
"""


def peers(status):
    if status["BackendState"] != "Running" or not status["Self"]["Online"]:
        raise ValueError("tailnet offline")
    suffix = status["MagicDNSSuffix"].lower()
    result = {}
    for peer in status["Peer"].values():
        # Synthetic service nodes (including ingress VIPs) aren't machines.
        if not peer.get("InNetworkMap") or not peer.get("OS") or not peer.get("ID"):
            continue
        name = peer["DNSName"].lower().rstrip(".")
        aliases = ()
        if (
            suffix
            and name.endswith("." + suffix)
            and re.fullmatch(r"[a-z0-9-]+", name.removesuffix("." + suffix))
            and re.fullmatch(r"[a-z0-9.-]+", suffix)
        ):
            aliases = (name, name.split(".")[0])
        for raw in peer["TailscaleIPs"]:
            addr = ipaddress.ip_address(raw)
            if (
                str(addr) in status["Self"]["TailscaleIPs"]
                or str(addr) in ("100.100.100.100", "fd7a:115c:a1e0::53")
                or not any(addr in pool for pool in POOLS)
            ):
                continue
            if str(addr) in result:
                raise ValueError("ambiguous peer")
            result[str(addr)] = (peer["ID"], aliases)
    if not result:
        raise ValueError("no peer routes")
    return result


def routes():
    return peers(json.loads(run("tailscale", "status", "--json", timeout=3)))


def image(root, ns, base, request):
    target = request["image"]
    if target != base:
        proof = receipt(root, ns, request["campaign"], request["recipe"])
        if not re.fullmatch(re.escape(REPO) + "@sha256:" + HEX, target) or (
            target != REPO + "@sha256:" + proof.read_text()
        ):
            raise ValueError("unverified campaign image")
    return target


def firewall(destinations):
    # Applied inside the disposable container netns, before any user code.
    rules = [
        "table inet campaign {",
        "chain output {",
        "type filter hook output priority 0; policy drop;",
        'oifname "lo" ip daddr 127.0.0.0/8 accept',
        'oifname "lo" ip6 daddr ::1 accept',
        'oifname "tap0" icmpv6 type { nd-neighbor-solicit, nd-neighbor-advert } accept',
    ]
    for family, version in [("ip", 4), ("ip6", 6)]:
        addresses = [
            str(a)
            for a in map(ipaddress.ip_address, destinations)
            if a.version == version
        ]
        if addresses:
            rules.append(
                'oifname "tap0" '
                + family
                + " daddr { "
                + ", ".join(addresses)
                + " } meta l4proto { tcp, udp } accept"
            )
    return ("\n".join(rules + ["}", "}", ""])).encode()


@contextmanager
def sandbox(target, destinations):
    name = "arc-shell-" + uuid.uuid4().hex
    aliases = [
        "--add-host=" + alias + ":" + ip
        for ip, (_, names) in (destinations or {}).items()
        for alias in names
    ]
    try:
        run(
            "podman",
            "run",
            "-d",
            "--name",
            name,
            "--pull=missing",
            "--timeout=40",
            "--rm",
            "--network=none" if destinations is None else "--network=" + NETWORK,
            *(["--dns=none"] if destinations is not None else []),
            *aliases,
            "--user=65532:65532",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--read-only",
            "--pids-limit=64",
            "--memory=512m",
            "--cpus=1",
            "--log-driver=none",
            "--tmpfs=/tmp:rw,nosuid,nodev,size=192m,mode=1777",
            "--entrypoint=/usr/bin/sleep",
            target,
            "35",
            timeout=12,
        )
        if destinations is None:
            yield name
            return
        pid = (
            run("podman", "inspect", "--format", "{{.State.Pid}}", name)
            .decode()
            .strip()
        )
        if not pid.isdecimal() or int(pid) <= 1:
            raise ValueError("no network namespace")
        # Enter only the rootless container's network namespace. The only
        # process in it until this succeeds is the trusted sleep above.
        batch = [
            "address flush dev tap0 scope link",
            "route flush table main",
            "route flush table main root ::/0",
        ]
        for ip in destinations:
            addr = ipaddress.ip_address(ip)
            batch.append(f"route add {addr}/{addr.max_prefixlen} dev tap0")
        run(
            "podman",
            "unshare",
            "nsenter",
            "-n",
            "-t",
            pid,
            "ip",
            "-batch",
            "-",
            data=("\n".join(batch) + "\n").encode(),
            timeout=4,
        )
        run(
            "podman",
            "unshare",
            "nsenter",
            "-n",
            "-t",
            pid,
            "nft",
            "-f",
            "-",
            data=firewall(destinations),
            timeout=4,
        )
        yield name
    finally:
        subprocess.run(
            ["podman", "rm", "--force", "--ignore", "-t", "0", name],
            stdout=subprocess.DEVNULL,
            timeout=8,
        )


def execute(name, payload, alive):
    if payload.get("purpose") == "product":
        # Older executors receive no script or files and cannot run a product online.
        payload = dict(
            purpose="prepare",
            environment={},
            script="exec python3 -I -B producer.py",
            files={"producer.py": payload["producer"], "input.json": payload["input"]},
        )
    preparation = payload.get("purpose") == "prepare"
    limit = (4 << 20) if preparation else 16000
    deadline = time.monotonic() + 20
    with subprocess.Popen(
        ["podman", "exec", "-i", name, "python3", "-I", "-B", "-c", EXEC],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL if preparation else subprocess.STDOUT,
    ) as proc:
        try:
            proc.stdin.write(json.dumps(payload).encode())
            proc.stdin.close()
            data = bytearray()
            while time.monotonic() < deadline and alive():
                if select.select([proc.stdout], [], [], 0.4)[0]:
                    block = os.read(proc.stdout.fileno(), 8192)
                    if not block:
                        if preparation:
                            if proc.wait(timeout=2) != 0 or not data:
                                return dict(
                                    error="Project preparation failed or produced no input."
                                )
                            return dict(prepared=base64.b64encode(data).decode())
                        return dict(
                            exit_code=proc.wait(timeout=2),
                            output=data.decode(errors="replace"),
                        )
                    data.extend(block)
                    if len(data) > limit:
                        return dict(error="Output too large. Select a smaller result.")
            return dict(
                error="Command cancelled or timed out. Check effects before retrying."
            )
        finally:
            if proc.poll() is None:
                proc.kill()
