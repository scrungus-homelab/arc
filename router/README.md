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
independently before assigning a deployment. Replace the router to revoke
all sessions immediately. Otherwise access lasts until the earliest token
expiry or five minutes. Logout is local.

Set ARC_ROUTED=1, ARC_ORIGIN and ARC_UPSTREAM on a controller after
installing the matching dashboard bundle. Supply ARC_INFERENCE_NAMESPACE
and ARC_EVALUATION_NAMESPACE together. Leave these unset for standalone use.
A shared origin requires trusted operators and separate browser profiles.
Block service worker registration while allowing the dashboard layout worker.
Expiry clears the page. An open dialog can retain draft text in the current
tab for manual copying after fresh same-owner verification. Logout discards it.
No actions are replayed.
A restart ends router sessions independently of running work.

## Pairing boundary

ARC_PAIRING_REQUIRED=1 currently disables subscription scheduling and exposes
a disconnected read-only state. Leave it off on existing connected deployments.
There is no live driver. The Job builder and mocked driver demonstrate the
contract only. Existing transfer supports prepare and collect on workspace
volumes. It cannot transport device challenges without persistence, and the
current runtime and admission policy intentionally reject login-v1.

Before enabling this path, specify a bounded authenticated in-memory channel
bound to one Job UID, attempt and namespace. Verify the pinned binary's stdio
start and completion shapes and login ID correlation. Keep the profile lock
shared with dispatch, reap orphan Jobs on restart, prove termination before
unlocking, and run subscription.inspect in a fresh runtime. Verify cancellation,
local logout after drain, expiry and absence of codes in logs and storage.
Local detection does not prove refresh or provider access. Those require
separate authorized checks. Never use a paid turn as an implicit probe.
