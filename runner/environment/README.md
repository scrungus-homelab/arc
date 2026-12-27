# Campaign environments

Run on Linux amd64 with rootless Podman. Supply the locally available, digest-pinned ARC sandbox base with Python 3.11, UID 65532 and no project tools. The base is a trusted operator input. Keep credentials out of the build context.

```sh
fixtures=$(mktemp -d)
bash tests/environments/prepare.sh "$fixtures"
bash tests/environments/cold.sh "$BASE" "$fixtures"
```

Preparation downloads the public fixtures separately. The test builds from verified bytes with networking disabled. It rejects path escapes, links, special files, set-ID bits and duplicate paths. The tools live under /opt/environment. The test containers run as UID 65532 with a read-only root, disposable scratch space, resource limits and no network.

The returned image ID identifies a temporary local image. The test removes it on exit. These probes do not issue agent turns or grant a campaign access to the image. Registry publication and activation require independent verification.

## Controller and dependency rehearsals

Use a disposable PostgreSQL database with a schema-creating account and the
controller's Python dependencies. Run these commands at the repository root
after preparing the public fixtures above. The Python process needs rootless
Podman access on the test host. The sandbox receives neither database access
nor a registry credential.

```sh
export BASE FIXTURES="$fixtures" PYTHONPATH="$PWD:$PWD/tests"
export ARC_TEST_POSTGRES=1
python3 -m unittest test_environments test_environment_state test_environment_dispatch
python3 tests/environments/provision.py
python3 tests/environments/reuse.py
```

The provisioning rehearsal uses the real MCP handlers, a synthetic turn and
a disposable schema. It imports an approved Go archive, queues a dependent
investigation, builds without networking, checks the version, verifies the
local image label and digest, activates the generation and runs a local HTTP
test. Fresh role probes and the empty-workspace Go test run under the
Codex research sandbox policy with the same digest. This exercises local
image selection only. It neither submits Kubernetes Jobs nor starts inference.

The reuse rehearsal builds a Python virtual environment from hashed wheels
and an npm development tree from local tarballs and a version 3 lock. Two
fresh containers import both fixtures with networking disabled. The npm
fixture deliberately fails if installation scripts run. These bundles cover
a single dependency root, exact versions and CommonJS resolution. Resolving
arbitrary repositories and workspaces still needs a trusted resolver.

## Shared toolkit size

Use a separate fixture directory for each refresh of the package indexes.
The preparation step downloads packages. The offline build checks the full
input manifest against a pinned digest and fails if the indexes have changed.
Inspect changes to package versions and integrity before updating the pin.

```sh
bash tests/environments/prepare-toolkit.sh
bash tests/environments/toolkit.sh
```

This builds an amd64 candidate using the hash-checked native executables
from the pinned base. It tests the tools as the sandbox user and measures
unique, uncompressed layers from the local image archive. The test removes
its local tag. The release image and its mandatory preflight stay in place
until the fleet migration and independent grader checks have passed.

## Release boundary

The controller stores approved catalog descriptors, request identities,
claim leases, verified evidence and activation history. Only a trusted
operator can import a version. A request supplies exact catalog identifiers.
The builder accepts no caller-provided build commands. A failed generation
leaves the active one in place. A controller restart can re-evaluate a
queued investigation from its requirements and the durable activation log.

The test publisher keeps its image in local storage. The trusted host service
uses rootless Podman, checks the returned registry manifest and compares its
config digest with the image ID that passed the probes. It stores receipts
under the namespace and campaign. The grant loop compares those receipts
with reserved operations, then records short-lived acknowledgements only
after updating the inference namespace. Job and Pod admission check the
launcher, exact image, operation, role, mounted input and output claims and
manifest. Ordinary jobs, chat, login, transfer and grading retain their pins.

## Host service

Install from trusted main with `runner/environment/install-service.sh` as the
homelab release operator. The two user services require rootless Podman,
Skopeo, an existing Kubernetes operator context, the release validation venv,
and user lingering. Keep the host checkout and store private. Build containers
have no access to the host kubeconfig, credentials or package network.

Prepare `~/.local/share/arc-environments/store/catalog.json` with a
`public` array of verified Tool descriptors, an optional `private` mapping
of controller namespace to descriptors and an optional `seeds` mapping of
namespace to campaign, repository and requirements records. Place verified
archives in `store/inputs/<sha256>`. Use only shareable content in layers.
Seeds apply only at epoch zero. Public Python and npm selectors require
explicit campaign host grants. The resolver uses a fixed registry GET
broker, disables install scripts and saves locked artifacts for reuse.
The resolver key includes its ABI. Bump it when changing compatible inputs.
Keep the receipt and lock directories across service updates.

Inspect `systemctl --user status arc-environments@{build,grants}.service`.
Use the journal for a failed stage. To stop new work, pause campaigns first,
allow in-flight operations to settle, then stop both services. Keep verified
images referenced by active or historical generations. Restore a previous
compatible generation from Campaign tools. A base upgrade automatically
queues verification before another reservation. No migration starts a
campaign or changes its allowance.

For the registry rehearsal, supply a disposable database and the test
catalog to `tests/environments/publication.py STORE BASE TOOL...`. Pass the
rendered matching stack and JSON result to `tests/environments/admission.py`.
This creates temporary policies bound only to a new test namespace. It uses
server-side dry runs for Jobs and Pods and deletes the test resources.

## Browser readiness

```sh
bash tests/environments/prepare-browser.sh
python3 tests/environments/browser.py
```

Start the preview and browser in the same shell command. Bind to
`127.0.0.1` and set `NO_PROXY=127.0.0.1 no_proxy=127.0.0.1` for that browser
process. Use Obscura's `--allow-private-network` option only for the local
preview. Codex gives each command a separate loopback namespace. A second
command cannot reuse the server from the first.

The first check runs the pinned CLI and matching worker twice in one
isolated container with only loopback. It serves a synthetic page, clicks a
button and checks both screenshot dimensions. The second check repeats the
preview under the research role's Codex policy. A denied local socket makes
this check exit nonzero and prevents the provisioning worker from publishing
the image. A successful container-only screenshot is insufficient.

## Campaign peer access

The installer also starts the rootless campaign shell dispatcher. Use a Linux host with
Tailscale on tailscale0, Podman, pasta with outbound interface binding, iproute2,
util-linux and nftables. Check the trust policy of every service on the tailnet first.
All workspaces share the host device identity. A device-only grant applies to every
campaign. Use application authentication for private resources.

The dispatcher uses operator exec streams to the same approved deployments as
environment publication. A controller sends one bounded command on a private
socket under a current chat or research grant. The host checks the image against
the release or an environment receipt. It creates a rootless network namespace,
installs exact routes and an output filter there, then starts the shell. No host
mounts, Kubernetes credentials, provider profile or network capabilities are
available to the command. The built-in Codex shell still handles local files and
public HTTPS. The peer shell has temporary storage and can stage selected repository text files.

Verify both IP families and a machine name against a disposable peer. Check
that a read-only test credential can read a known file and cannot write. Test
UDP on another port. Confirm the source address on the peer and verify that
host, service, metadata and public addresses fail. Withdraw the grant during
a long read and check that the container exits. Never include keys in a command
or print raw request bodies.

For rollback stop and disable the arc-peer-shell user service, remove any
remaining disposable arc-shell containers from this deployment and revert
the release. No host firewall or global routing changes need undoing.
