# Isolated environment rehearsal

Run on Linux amd64 with rootless Podman. Supply the locally available, digest-pinned ARC sandbox base with Python 3.11, UID 65532 and no project tools. The base is a trusted operator input. Keep credentials out of the build context.

```sh
fixtures=$(mktemp -d)
bash tests/environments/prepare.sh "$fixtures"
bash tests/environments/cold.sh "$BASE" "$fixtures"
```

Preparation downloads the public fixtures separately. The test builds from verified bytes with networking disabled. It rejects path escapes, links, special files, set-ID bits and duplicate paths. The tools live under /opt/environment. The test containers run as UID 65532 with a read-only root, disposable scratch space, resource limits and no network.

The returned image ID identifies a temporary local image. The test removes it on exit. These probes do not issue agent turns or grant a campaign access to the image. Registry publication and activation require independent verification.
