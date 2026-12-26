#!/bin/bash
# Network access ends here. The build checks the full input manifest offline.
set -euo pipefail
: "${FIXTURES:?prepared input directory required}"
cd "$FIXTURES"
curl -fsS --proto '=https' --max-time 60 --max-filesize 26000000 -O \
  https://files.pythonhosted.org/packages/31/91/1042d0966a30e937df500daed63e1f61018714406ce4023c8a6e6d2dcf7c/uv-0.9.18-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl
mkdir -p inputs
podman run --rm --no-hosts --security-opt=no-new-privileges --memory=1g --pids-limit=96 \
  --mount type=bind,src="$PWD/inputs",dst=/verified \
  docker.io/library/python@sha256:42cf2422587a3dac0e0a3674a4d86f01570d5d7260588f3845f51e6176d8134b sh -ec '
sed -i s,http://deb,https://deb,g /etc/apt/sources.list.d/debian.sources
apt-get -o Acquire::Retries=1 update
apt-get -y --no-install-recommends --download-only -o Dir::Cache::archives=/verified install \
  git patch ripgrep fd-find jq sqlite3 curl wget ldnsutils unzip xz-utils zip gcc g++ libc6-dev make pkg-config time procps hyperfine
cd /verified
python3 -Im pip download --disable-pip-version-check --only-binary=:all: yq==3.4.3 argcomplete==3.9.3 PyYAML==6.0.5 tomlkit==0.15.3 xmltodict==1.1.1
sha256sum *.deb *.whl >SHA256SUMS'
