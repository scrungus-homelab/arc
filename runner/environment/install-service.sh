#!/usr/bin/env bash
# Run on the trusted host in the verified release checkout.
set -euo pipefail
umask 077
root="$HOME/.local/share/arc-environments"
version=$(git rev-parse HEAD)
target="$root/releases/$version"
test -x "$HOME/.local/share/arc-release/validation/bin/python"
test -s "$root/store/catalog.json"
mkdir -p "$target" "$HOME/.config/systemd/user"
git archive HEAD arc_lab runner/environment | tar -x -C "$target"
install -m 600 "$target/runner/environment/arc-environments@.service" "$HOME/.config/systemd/user/"
install -m 600 "$target/runner/environment/arc-peer-shell.service" "$HOME/.config/systemd/user/"
ln -s "$target" "$root/next.$$"
mv -Tf "$root/next.$$" "$root/current"
systemctl --user daemon-reload
systemctl --user enable arc-environments@{build,grants}.service arc-peer-shell.service
systemctl --user restart arc-environments@{build,grants}.service arc-peer-shell.service
systemctl --user is-active arc-environments@{build,grants}.service arc-peer-shell.service
