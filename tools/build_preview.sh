#!/usr/bin/env bash
# Build a reviewed, archived ARC tree. Never run arbitrary PR builds on the release runner.
set -euo pipefail
umask 077
rev=${1:?expected candidate commit}
registry=${2:?expected image registry}
[[ "$rev" =~ ^[0-9a-f]{40}$ && "$registry" =~ ^[a-z0-9][a-z0-9.-]*(:[0-9]+)?$ ]]
[[ $(podman info --format '{{.Host.Security.Rootless}}') == true ]]
test ! -e revision && test ! -e preview.json || exit 1
printf '%s\n' "$rev" > revision
cd src
for role in subscription transfer evaluator controller; do
    case "$role" in
        controller) recipe=Containerfile.controller ;;
        evaluator) recipe=Containerfile.checks ;;
        *) recipe=runner/native/Containerfile.$role ;;
    esac
    image="localhost/arc-preview-$role:$rev"
    podman build --layers --label "org.opencontainers.image.revision=$rev" -f "$recipe" -t "$image" .
    podman run --rm --network=none --read-only --cap-drop=all --entrypoint python3 "$image" -B -c '
from pathlib import Path
import sys
role = sys.argv[1]
root = Path("/opt/arc" if role=="subscription" else "/app")
sys.path.insert(0,str(root))
import arc_lab.controller.mounted
if role == "controller":
    import arc_lab.controller.server
    assert (root/"arc_lab/controller/dist/index.html").is_file()
if role == "subscription":
    assert all((root/name).is_file() for name in ["mcp_stdio.py","turn.py","diagnostics.py"])
' "$role"
done
export SUBSCRIPTION_IMAGE="localhost/arc-preview-subscription:$rev"
podman run --rm --network=none --read-only --cap-drop=all --entrypoint sh "$SUBSCRIPTION_IMAGE" \
    -ec 'cd /opt/tools && sha256sum -c hashes && ./codex --version'
podman run --rm --pull=never --network=none --read-only --cap-drop=all \
    --security-opt=no-new-privileges --user=65532:65532 --workdir=/work \
    --memory=2g --cpus=2 --pids-limit=256 \
    --tmpfs=/work:rw,nodev,nosuid,size=256m,mode=1777 \
    --tmpfs=/tmp:rw,nodev,nosuid,size=1g,mode=1777 \
    --tmpfs=/profile:rw,nodev,nosuid,size=16m,mode=1777 \
    -e PYTHONPATH=/opt/arc --entrypoint python3 -i "$SUBSCRIPTION_IMAGE" -B - \
    < runner/native/loopback_check.py
for role in controller subscription transfer evaluator; do
    podman push --quiet --digestfile "../pin-$role" "localhost/arc-preview-$role:$rev" \
        "docker://$registry/arc/$role:preview-$rev"
done
