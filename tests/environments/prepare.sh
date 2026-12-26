#!/usr/bin/env bash
# Public synthetic test fixtures only. Run outside the network-disabled builder.
set -euo pipefail
umask 077
mkdir -p "${1:?fixture directory required}"
cd "$1"
curl -fsS --proto '=https' --max-filesize 70771336 --max-time 100 \
    https://dl.google.com/go/go1.27.5.linux-amd64.tar.gz -o go.tar.gz
echo '174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91  go.tar.gz' |sha256sum -c -
podman run --rm --network=none --read-only --cap-drop=all --user 65532:65532 \
    docker.io/library/node@sha256:7cc56ef285a8568121537d17b05e72128f01b89c54607b51acf084a50ef483f3 \
    tar --format=ustar --mtime=@0 --owner=0 --group=0 --numeric-owner -C /usr/local \
    --transform='s,^,node/,' -cf - bin/node | gzip -n -1 >node.tar.gz
echo 'daae0238998d913e832f779fdd864a972fc0aac2499ebe1dad55282fa5062ede  node.tar.gz' |sha256sum -c -
podman run --rm --network=none --read-only --cap-drop=all --user 65532:65532 \
    docker.io/library/node@sha256:7cc56ef285a8568121537d17b05e72128f01b89c54607b51acf084a50ef483f3 \
    tar --format=gnu --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -C /usr/local \
    --transform='s,^,node/,' --dereference --hard-dereference -cf - bin/node lib/node_modules/npm \
    | gzip -n -1 >node-npm.tar.gz
echo 'f82128a0ae7ca44a61c513192ea7f741a8c3743c6deb9f29d9c70d3b4d153359  node-npm.tar.gz' |sha256sum -c -
