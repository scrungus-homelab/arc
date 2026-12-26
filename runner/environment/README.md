# Isolated environment rehearsal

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

The test publisher keeps its image in local storage. A production publisher
must independently bind the verified image to the approved registry,
repository and manifest digest. Admission must enforce the exact workspace,
role and operation binding before any live activation. The existing admission
policy still pins the shared subscription image. Keep this policy in place
until a trusted publisher and admission path can be rehearsed together.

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
