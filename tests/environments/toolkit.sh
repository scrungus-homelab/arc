#!/bin/bash
# Measure an isolated candidate shared layer without touching release tags.
set -euo pipefail
: "${BASE:?pinned native base required}" "${FIXTURES:?prepared input directory required}"
[[ $BASE =~ @sha256:[0-9a-f]{64}$ ]]
tmp=$(mktemp -d)
tag=localhost/arc-toolkit-$(basename "$tmp" | tr A-Z a-z)
trap 'podman image rm --ignore "$tag" >/dev/null; rm -rf "$tmp"' EXIT
mkdir "$tmp/inputs"
cp "$FIXTURES"/inputs/{*.deb,*.whl,SHA256SUMS} "$FIXTURES"/{node-npm.tar.gz,uv-*.whl} "$tmp/inputs/"
cp -r arc_lab "$tmp/"
find "$tmp/arc_lab" -name __pycache__ -type d -prune -exec rm -rf {} +
cp runner/native/{turn.py,mcp_stdio.py,diagnostics.py,hashes} "$tmp/"
cp tests/environments/Containerfile.toolkit "$tmp/Containerfile"
(
  cd "$tmp/inputs"
  echo "49ea1cb7055331b01d540c37e264ebef2312d6681818cea0f4f76766d82b5ae9  SHA256SUMS"| sha256sum -c -
  echo "3332188fd8d96a68e5001409a52156dced910bf1bc41ec3066534cffcd46eb68  uv-0.9.18-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl" >>SHA256SUMS
  echo "f82128a0ae7ca44a61c513192ea7f741a8c3743c6deb9f29d9c70d3b4d153359  node-npm.tar.gz" >>SHA256SUMS
  sha256sum --quiet -c SHA256SUMS
  test "$(wc -l <SHA256SUMS)" -eq "$(find . -type f ! -name SHA256SUMS|wc -l)"
)
podman build -q --network=none --pull=never --build-arg BASE="$BASE" -t "$tag" "$tmp"
podman run --rm --pull=never --network=none --read-only --cap-drop=all --user 65532:65532 \
  --tmpfs /tmp:size=192m,mode=1777 --env HOME=/tmp --entrypoint /bin/bash "$tag" -ec '
for tool in bash ls find grep sed awk git diff patch rg fd jq yq sqlite3 curl wget drill zip unzip tar python3 pip uv node npm gcc g++ make pkg-config time ps hyperfine; do
  command -v "$tool" >/dev/null || { echo "missing $tool"; exit 1; }
done
echo "foo: bar" | yq -r .foo |grep -qx bar
python3 -m venv /tmp/test
python3 -I -B -c "import sys; sys.path.insert(0,\"/opt/arc\"); import arc_lab.controller.session"
node --version && npm --version && uv --version && /opt/tools/codex --version
echo "int main(void){return 0;}" | gcc -x c - -o /tmp/test-c
! command -v rustc && ! command -v go
'
podman save --format docker-archive "$tag" | python3 tests/environments/measure.py
