"""Synthetic same-job preview. Runs only in a network-isolated probe container."""

import subprocess
from arc_lab.controller.session import BASE, environment_args
from .builder import probe

PREVIEW = [
    "/usr/local/bin/python3",
    "-I",
    "-c",
    r"""
from http.server import HTTPServer,SimpleHTTPRequestHandler
from pathlib import Path
import os, struct, subprocess, threading, time, json
assert {line.split(":")[0].strip() for line in open("/proc/net/dev") if ":" in line} <= {"lo"}
Path("/tmp/arc").mkdir(exist_ok=True)
Path("index.html").write_text('<button onclick="this.innerText=123">click</button>')
try:
    server = HTTPServer(("127.0.0.1",0),SimpleHTTPRequestHandler)
except PermissionError:
    raise SystemExit(77)
with server as preview:
    threading.Thread(target=preview.serve_forever,daemon=True).start()
    for width in (1440,390):
        start=time.monotonic()
        png=Path(f"/tmp/arc/test-{width}.png")
        result=subprocess.check_output([
            "/opt/environment/obscura/bin/obscura","--allow-private-network","fetch",
            f"http://127.0.0.1:{preview.server_port}/",
            "--eval","(()=>{let b=document.querySelector('button');b.click();return b.innerText})()",
            "--screenshot",str(png)
        ],env=dict(
            os.environ, NO_PROXY="127.0.0.1", no_proxy="127.0.0.1",
            OBSCURA_SHOT_W=str(width), OBSCURA_SHOT_H="900",
        ),timeout=45)
        assert str(json.loads(result)["evaluation"])=="123"
        assert struct.unpack(">II",png.read_bytes()[16:24]) == (width,900)
        print(width,"pixel screenshot and click in",round(time.monotonic()-start,2),"seconds")
    preview.shutdown()
""",
]


class LoopbackDenied(ValueError):
    pass


def verify_preview(image):
    # The outer namespace has no route to private hosts. Also exercise the
    # real Codex sandbox inside it. A successful bare probe is insufficient.
    try:
        return probe(
            image,
            ["/bin/sh", "-ec", 'mkdir -p /tmp/arc && exec "$@"', "preview", *BASE]
            + environment_args(None)
            + ["sandbox", "-P", "arc", "--", *PREVIEW],
        )
    except subprocess.CalledProcessError as exc:
        if exc.returncode == 77:
            raise LoopbackDenied("Local preview socket denied") from None
        raise
