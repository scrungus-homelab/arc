"""Offline registry client in an isolated container. Host serves bounded GETs only."""

import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit


def fetch(path):
    print(path, flush=True)
    count = int(sys.stdin.buffer.readline())
    if not 0 < count <= 256 << 20:
        raise ValueError("missing registry object")
    blob = sys.stdin.buffer.read(count)
    if len(blob) != count:
        raise ValueError("short artifact")
    return blob


class Mirror(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        try:
            path = urlsplit(self.path).path
            if path.startswith("/simple/"):
                data = json.loads(fetch(path))
                for f in data["files"]:
                    if not f["url"].startswith(
                        "https://files.pythonhosted.org/packages/"
                    ):
                        raise ValueError("unexpected wheel host")
                    f["url"] = self.server.local + urlsplit(f["url"]).path
                    f.pop("core-metadata", None)
                    f.pop("dist-info-metadata", None)
                mime = "application/vnd.pypi.simple.v1+json"
                body = json.dumps(data).encode()
            else:
                body = fetch(path)
                mime = "application/octet-stream"
                if not path.endswith((".whl", ".tgz")):
                    mime = "application/json"
                    body = body.replace(
                        b"https://registry.npmjs.org/",
                        (self.server.local + "/").encode(),
                    )
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception:
            self.send_error(404)


def main(kind, packages):
    os.chdir("/tmp")
    mirror = HTTPServer(("127.0.0.1", 0), Mirror)
    url = mirror.local = "http://127.0.0.1:" + str(mirror.server_port)
    threading.Thread(target=mirror.serve_forever, daemon=True).start()
    dest = Path("python-deps" if kind == "pip" else "node-deps")
    dest.mkdir()

    def resolve(*args):
        subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=dict(HOME="/tmp", PATH="/usr/local/bin:/usr/bin:/bin"),
            timeout=160,
            check=True,
        )

    if kind == "pip":
        resolve(
            "python3",
            "-Im",
            "pip",
            "download",
            "--no-cache-dir",
            "--disable-pip-version-check",
            "--retries=0",
            "--only-binary=:all:",
            "--index-url",
            url + "/simple",
            "-d",
            str(dest),
            *[name + "==" + v for name, v in packages.items()]
        )
        pins = []
        for file in sorted(dest.glob("*.whl")):
            name, v = file.name.split("-")[:2]
            pins.append(
                name
                + "=="
                + v
                + " --hash=sha256:"
                + hashlib.file_digest(file.open("rb"), "sha256").hexdigest()
            )
        (dest / "requirements.txt").write_text("\n".join(pins) + "\n")
    else:
        pkg = dict(
            name="arc-dependencies",
            version="1.0.0",
            private=True,
            devDependencies=packages,
        )
        Path("package.json").write_text(json.dumps(pkg))
        resolve(
            "npm",
            "install",
            "--ignore-scripts",
            "--package-lock-only",
            "--no-audit",
            "--no-fund",
            "--fetch-retries=0",
            "--registry=" + url,
        )
        lock = json.loads(Path("package-lock.json").read_bytes())
        for name, item in lock["packages"].items():
            if not name:
                continue
            path = urlsplit(item["resolved"]).path
            filename = hashlib.sha256(path.encode()).hexdigest() + ".tgz"
            if not (dest / filename).exists():
                import base64

                data = fetch(path)
                if (
                    item["integrity"]
                    != "sha512-"
                    + base64.b64encode(hashlib.sha512(data).digest()).decode()
                ):
                    raise ValueError("artifact integrity error")
                (dest / filename).write_bytes(data)
            item["resolved"] = "file:" + filename
        (dest / "package-lock.json").write_text(json.dumps(lock, sort_keys=True))
        (dest / "package.json").write_text(json.dumps(pkg, sort_keys=True))
    buf = io.BytesIO()
    import gzip

    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz, tarfile.open(
        mode="w|", fileobj=gz
    ) as output:
        for file in sorted(dest.iterdir()):
            member = tarfile.TarInfo(str(file))
            member.size = file.stat().st_size
            with file.open("rb") as data:
                output.addfile(member, data)
    print("RESULT", len(buf.getbuffer()), flush=True)
    sys.stdout.buffer.write(buf.getbuffer())


if __name__ == "__main__":
    main(sys.argv[1], json.loads(sys.argv[2]))
