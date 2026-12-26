"""Measure uncompressed content once per distinct layer in a single image."""

import hashlib
import json
import sys
import tarfile


def measure(stream):
    layers = {}
    manifest = None
    with tarfile.open(fileobj=stream, mode="r|") as archive:
        for item in archive:
            if not item.isfile():
                continue
            if item.name == "manifest.json":
                [manifest] = json.load(archive.extractfile(item))
            elif item.name.endswith(".tar"):
                digest = hashlib.file_digest(
                    archive.extractfile(item), "sha256"
                ).hexdigest()
                layers[item.name] = (digest, item.size)
    if not manifest or not manifest["Layers"]:
        raise ValueError("missing layer manifest")
    return sum(dict(layers[path] for path in manifest["Layers"]).values())


if __name__ == "__main__":
    size = measure(sys.stdin.buffer)
    print(f"Shared ARC image {size:,} bytes ({size/2**20:.1f} MiB)")
    if size >= 2**30:
        print("Review required. Shared toolkit exceeds the 1 GiB target.")
