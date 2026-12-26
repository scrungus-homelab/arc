# Optional single-owner router

Build from this directory alone. No controller image depends on Go or the
identity libraries. Preload the pinned modules with `go mod download` using
Go 1.26.8 and install the controller requirements in an isolated Python
environment. Run this offline test from the ARC root with that environment active.

```sh
(cd router && GOPROXY=off ARC_TEST_HANDLER=1 go test -race -count=1 ./...)
```

The suite uses a temporary TLS issuer, generated signing key, discovery,
JWKS, code exchange, two synthetic upstreams and the actual HTTP handler
with a simulated profile driver. The handler starts without a scheduler.
The cookie jar is simulated by the HTTP tests. The dashboard browser tests
use intercepted API responses in separate contexts.

```sh
export ARC_HOME="$(mktemp -d)"
ARC_TEST_ROUTER=1 python3 -B -m unittest discover -s tests -v
(cd frontend && npm ci --offline && npm run check && npm run lint && npm test && npm run build && npm run test:browser)
(cd router && GOPROXY=off CGO_ENABLED=0 go build -buildvcs=false -mod=readonly -trimpath -o "$ARC_HOME/router" .)
git diff --check
```

Install the optional MCP requirements, cache npm dependencies and install the
Playwright browser first. For database coverage use a disposable local PostgreSQL
cluster with PGHOST set to its private Unix socket directory, PGDATABASE and
PGUSER set explicitly, and export ARC_TEST_POSTGRES=1. ARC_TEST_DATABASES=1
also creates and drops two random test databases and requires CREATEDB.
Never run those checks against a persistent server.

## Release boundary

Run the router behind a trusted TLS terminator preserving the public Host.
Use one replica with replacement, no cluster credentials, and no fallback.
Suppress callback query and header logging across the whole ingress path.
Mount private CA PEM at /config/ca.pem and operator-generated JSON at
/config/router.json. Use the exact fields in Config and Route from main.go.
The issuer and origin are HTTPS URLs. The client is confidential, named
`arc`, with an exact origin plus `/_arc/callback` redirect. Users and Admins
name the two required group claims in the signed lab_access array.
Each target is the derived HTTP Service URL checked by config.go.
Provision independent random base64url secrets of at least 32 characters.
Never commit populated configuration. Provide a private writable memory
volume at /enrollment for pending references. Match the verified subject
independently before assigning a deployment. Logout revokes the current local session immediately. A ready workspace gets a one-hour session when Kanidm
provides a refresh token. The router rotates the token on
demand and checks signed identity, roles and route binding at least every five
minutes of use. A login without refresh credentials retains the shorter token
or five-minute deadline. Logout is local.

Set ARC_ROUTED=1, ARC_ORIGIN and ARC_UPSTREAM on a controller after
installing the matching dashboard bundle. Supply ARC_INFERENCE_NAMESPACE
and ARC_EVALUATION_NAMESPACE together. Leave these unset for standalone use.
A shared origin requires trusted operators and separate browser profiles.
Block service worker registration while allowing the dashboard layout worker.
Opening a second tab uses a separate temporary handoff cookie.
After a session change, a tab may retry one read for the same workspace.
Only the session endpoint confirms sign-out. Transient outages hide the
dashboard during revalidation and keep unsaved edits in the tab. Following
expiry and fresh same-workspace verification, a numeric budget draft can
reopen with current campaign data. The tab uses session storage for up to
one minute across that reload. Other drafts can be copied. No writes replay.

### Optional restart continuity

Run one router with Recreate and set ARC_SESSION_DIR to a private writable
volume. Mount an independent random 32-byte binary key at /session-key/key.
Only the router needs these mounts. The router atomically saves completed
refreshable sessions in an authenticated, encrypted file. Pending OAuth
requests and cross-origin handoffs remain in memory. Keep this ephemeral
session database out of backups. Never restore an older snapshot.

On restart the router discards expired or changed bindings. The first request
must rotate the refresh token and verify the same subject, current group claims
and workspace before access. The absolute one-hour deadline stays fixed.
Without ARC_SESSION_DIR a restart ends all sessions. To revoke all persisted
sessions, stop the router, remove sessions.v1 from its dedicated volume, and
restart. Rotate the key while stopped if required. An unreadable snapshot
blocks startup.

## Device login

Personal controllers with `ARC_PAIRING_REQUIRED=1` dispatch work only while
the paired account is connected, the expected identity matches and no device
operation is in progress. A login failure disconnects the account. Routed
personal stacks use `ARC_DEVICE_LOGIN=1` for setup.

Each operation gets a new, tokenless subscription Job. The controller checks its
pinned spec, namespace, owner reference, Job UID and Pod UID before opening a
single TLS 1.3 connection on 8443. Use an independent CA per deployment, client
SAN arc-scheduler and server SAN arc-pairing. The server reads its identity
from a read-only projection. The start exchange binds mode, operation digest,
namespace and both UIDs before the profile is opened. Only the opaque progress
handle held by the initiating page can retrieve the challenge. No general RPC
or file transfer is accepted.

The launcher takes the same exclusive profile lock as subscription turns. A
matching device completion and local credential check are required before
the controller can acknowledge the login. A second probe Job checks the saved
profile. A disconnected stream aborts the launcher. On restart the controller
waits for outstanding Jobs to terminate, bounded by their deadlines. A durable
incomplete marker blocks use of ambiguous credentials. Clear an interrupted
login explicitly before trying again. Clearing runs local logout against the
dedicated profile and does not revoke the provider account.

Exercise with `python3 -B -m unittest discover -s tests -p test_pairing.py`
in the controller test environment with OpenSSL. These tests use synthetic
provider messages. Local session detection proves neither provider access nor
renewal. Verify both separately before considering campaign dispatch.

## Admin workspace access

Choose **Admin** on your dashboard to open `/_arc/admin` on the trusted entry host. The previous `/_arc/workspaces` link opens the same page. Only the verified owner
with the admin claim and isolated origins enabled can list active deployments.
Optional `ARC_WORKSPACE_LABELS` JSON maps stack IDs to display names. It has no
effect on permissions. Use the stack ID to distinguish duplicate names.

Each explicit selection opens the live workspace in a new tab with normal
workspace controls. Operations affect real user data and can consume the
user's campaign budget. The router records entry and POST paths in its log
under the owner role. Controller activity still belongs to the target stack.

A same-origin POST with CSRF protection issues a single-use 30-second transfer.
The isolated host gets a fresh session cookie and CSRF token. The child
references its parent server-side and depends on its lifetime and renewal.
Logging out of the child ends that session. Logging out of the owner ends
access for all its children. A route withdrawal invalidates its epoch.
Delegations are memory-only. Reopen the picker after a router replacement.
