#!/bin/bash
set -euo pipefail
cd "${FIXTURES:?supply a private fixture directory}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
(
  cd "$tmp"
  curl -fsSL --proto '=https' --max-filesize 120000000 --max-time 90 -o release.tgz \
    https://github.com/h4ckf0r0day/obscura/releases/download/v0.2.9/obscura-x86_64-linux.tar.gz
  echo 'c96b3997f6a9993b113d3f680d4c0799583dace51bc6329803b34d9ec9c71b25  release.tgz' | sha256sum -c - >&2
  tar -xzf release.tgz --no-same-owner --no-same-permissions obscura obscura-worker
  tar --format=ustar --mtime=@0 --owner=0 --group=0 --numeric-owner --mode=0555 \
    --transform='s,^,obscura/bin/,' -cf - obscura obscura-worker
) |gzip -n -1 >obscura.tar.gz
echo 'df61532934e2272dc09ad7261036f05d69b5f6e202e6f3fb633bf2c04171d97f  obscura.tar.gz'|sha256sum -c -
