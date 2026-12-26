"""Synthetic, fully offline wheel and npm installs, then two cold process starts."""

import base64
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import tarfile
import tempfile
import zipfile
from arc_lab.environment_recipe import shell_environment
from runner.environment.builder import Archive, compose, probe
from runner.environment.provision import verify


def tar(files):
    out = BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as archive:
        for path, data in files.items():
            member = tarfile.TarInfo(path)
            member.size = len(data)
            archive.addfile(member, BytesIO(data))
    return out.getvalue()


def bundle(root, name, inputs):
    data = tar({name + "/" + k: v for k, v in inputs.items()})
    path = root / name
    path.write_bytes(data)
    return Archive(name, "1", len(data), hashlib.sha256(data).hexdigest()), path


def python_bundle(root):
    out = BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("sample.py", "answer = 42")
        prefix = "sample-1.0.dist-info/"
        z.writestr(
            prefix + "WHEEL",
            "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        )
        z.writestr(
            prefix + "METADATA", "Metadata-Version: 2.1\nName: sample\nVersion: 1.0\n"
        )
        z.writestr(prefix + "RECORD", "sample.py,,\n")
    data = out.getvalue()
    lock = "sample==1.0 --hash=sha256:" + hashlib.sha256(data).hexdigest()
    return bundle(
        root,
        "python-deps",
        {"sample-1.0-py3-none-any.whl": data, "requirements.txt": lock.encode()},
    )


def node_bundle(root):
    pkg = dict(name="sample", version="1.0.0", scripts=dict(install="exit 99"))
    data = tar(
        {
            "package/index.js": b"module.exports=42",
            "package/package.json": json.dumps(pkg).encode(),
        }
    )
    manifest = dict(
        name="fixture", version="1.0.0", devDependencies={"sample": "file:sample.tgz"}
    )
    dep = dict(
        version="1.0.0",
        resolved="file:sample.tgz",
        dev=True,
        integrity="sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode(),
    )
    lock = dict(lockfileVersion=3, packages={"": manifest, "node_modules/sample": dep})
    return bundle(
        root,
        "node-deps",
        {
            "sample.tgz": data,
            "package.json": json.dumps(manifest).encode(),
            "package-lock.json": json.dumps(lock).encode(),
        },
    )


def main():
    with tempfile.TemporaryDirectory() as tmp:
        node = Archive(
            "node",
            "22.22.0",
            52046065,
            "f82128a0ae7ca44a61c513192ea7f741a8c3743c6deb9f29d9c70d3b4d153359",
        )
        inputs = [
            (node, Path(os.environ["FIXTURES"]) / "node-npm.tar.gz"),
            python_bundle(Path(tmp)),
            node_bundle(Path(tmp)),
        ]
        with compose(os.environ["BASE"], inputs) as image:
            for archive, _ in inputs:
                verify(image, archive)
            settings = shell_environment([a.name + "@" + a.version for a, _ in inputs])
            for _ in range(2):
                assert (
                    probe(
                        image,
                        [
                            "/usr/bin/env",
                            *[k + "=" + v for k, v in settings.items()],
                            "/bin/sh",
                            "-ec",
                            """
test -z "$(ls -A)"
python -c 'import sample; print(sample.answer)'
echo '{"scripts":{"test":"node check.js"}}' >package.json
echo 'console.log(require("sample"))' >check.js
npm --offline --silent test
test ! -e node_modules
test ! -e package-lock.json
""",
                        ],
                    )
                    == "42\n42\n"
                )
                print("Fresh Python and Node imports passed", image)


if __name__ == "__main__":
    main()
