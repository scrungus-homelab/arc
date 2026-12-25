"""Private rootless build worker. No controller, registry login or model session."""

import hashlib
import json
import re
import subprocess
import tempfile
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Archive:
    name: str
    version: str
    size: int
    sha256: str

    def stage(self, source, dest):
        if not 0 < self.size <= 256 << 20:
            raise ValueError("invalid artifact size")
        h = hashlib.sha256()
        with source.open("rb") as src, dest.open("xb") as dst:
            remaining = self.size
            while chunk := src.read(min(remaining + 1, 1 << 20)):
                remaining -= len(chunk)
                if remaining < 0:
                    raise ValueError("oversized artifact")
                h.update(chunk)
                dst.write(chunk)
        if remaining or h.hexdigest() != self.sha256:
            raise ValueError("artifact integrity check failed")
        dest.chmod(0o444)


def recipe(base, archives):
    if not re.fullmatch(r"[a-z0-9][a-z0-9./:_-]+@sha256:[a-f0-9]{64}", base):
        raise ValueError("pin the trusted sandbox base")
    if not 1 <= len(archives) <= 8 or len({a.name for a in archives}) != len(archives):
        raise ValueError("expected distinct tool requirements")
    for a in archives:
        if not re.fullmatch("[a-z][a-z0-9_-]{0,47}", a.name) or not re.fullmatch(
            "[a-zA-Z0-9._+-]{1,80}", a.version
        ) or not re.fullmatch("[a-f0-9]{64}", a.sha256):
            raise ValueError("invalid tool identity")
    payload = dict(builder=1, platform="linux/amd64", base=base,
                   inputs=[asdict(a) for a in sorted(archives, key=lambda a: a.name)])
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


@contextmanager
def compose(base, inputs):
    key = recipe(base, [a for a, _ in inputs])
    with tempfile.TemporaryDirectory() as path:
        root = Path(path)
        (root / "empty").mkdir()
        (root / "unpack.py").write_bytes(Path(__file__).with_name("unpack.py").read_bytes())
        instructions = [f"FROM {base} AS builder", "USER 0",
                        "COPY --chown=65532:65532 empty/ /opt/environment/",
                        "COPY --chmod=0444 unpack.py /unpack.py", "USER 65532:65532"]
        for archive, source in sorted(inputs, key=lambda pair: pair[0].name):
            archive.stage(source, root / ("input-" + archive.name))
            instructions.append(f"RUN --mount=type=bind,source=input-{archive.name},target=/input,ro "
                                f"/usr/local/bin/python3 -I -B /unpack.py {archive.name}")
        instructions.extend([f"FROM {base}", "COPY --from=builder /opt/environment/ /opt/environment/",
                             f"LABEL arc.environment.recipe={key}", "USER 65532:65532"])
        (root / "Containerfile").write_text("\n".join(instructions) + "\n")
        name = "localhost/arc-probe-" + uuid.uuid4().hex
        try:
            subprocess.run(["podman", "build", "--pull=never", "--network=none", "--no-cache",
                            "--cap-drop=all", "--memory=2g", "--cpu-quota=200000", "--cpu-period=100000",
                            "--force-rm", "-q", "-t", name, path], check=True, timeout=180)
            image = subprocess.check_output(["podman", "image", "inspect", "--format", "{{.ID}}", name],
                                            text=True, timeout=20).strip()
            if not re.fullmatch("[a-f0-9]{64}", image):
                raise ValueError("unexpected image identity")
            yield image
        finally:
            subprocess.run(["podman", "image", "rm", "--ignore", name], timeout=20, check=False)


def probe(image, command):
    return subprocess.check_output([
        "podman", "run", "--pull=never", "--rm", "--network=none", "--read-only",
        "--cap-drop=all", "--security-opt=no-new-privileges", "--user=65532:65532",
        "--memory=2g", "--cpus=2", "--pids-limit=256", "--timeout=120",
        "--tmpfs=/work:rw,nodev,nosuid,size=256m,mode=1777",
        "--tmpfs=/tmp:rw,nodev,nosuid,size=1g,mode=1777",
        "--workdir=/work", "--env=HOME=/tmp",
        "--entrypoint", command[0], image, *command[1:]
    ], timeout=135, text=True)
