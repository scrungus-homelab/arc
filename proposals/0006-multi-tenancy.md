# 0006 — Multi-tenancy with independently editable ARC deployments

**2026-12-26** Remaining acceptance work is tracked in [0017](0017-end-to-end-cleanup.md). The original design and rollout record follow.

**Status** In progress · **Updated** 2026-12-24 · **Baseline** ARC [692ba8b](https://github.com/scrungus/arc/tree/692ba8b), infrastructure `1869f75`

**Implementation handoff** See the [overnight assignment and checks](#overnight-implementation-handoff) after the design.

**Decision requested** Approve one Kanidm OIDC router at `arc.lab` and one deployment per account on the existing K3s cluster. Start with the current administrator and one regular user.

## Executive summary

Everyone opens `arc.lab` and signs in through Kanidm at `auth.lab`. After login, every request goes to the signed-in user's deployment. The administrator keeps the existing campaigns and runs `main`. Each regular user starts with an empty workspace, connects their own Codex account and can change the entire ARC application on `users/<id>` in the same repository.

The unit of isolation is a deployment. Reuse the current single-owner dashboard, scheduler and database schema. Add a router, a deployment map and one repeatable deployment template. No shared campaign database, tenant columns, per-user DNS, extra cluster, registration portal or new provisioning service.

The pilot assumes trusted homelab users with separate browser profiles. An owner who edits ARC can access everything their deployment can access. Protect other accounts and the platform even if a controller changes. Do not offer this design to mutually untrusted customers.

## Three responsibilities

| Owner | Responsibility | Boundary |
| --- | --- | --- |
| Homelab | Kanidm identity, accounts.lab grants, Unix accounts, homes and optional Telegram assistants | Only the ARC application grant and deployment integration are in scope. Host provisioning and Telegram setup are separate. |
| ARC Router | OIDC login, sessions, entitlement checks, deployment lookup and routing | One operator-controlled release. No cluster write access, campaign logic or Codex credentials. |
| ARC instance | Dashboard, Codex connection, campaigns, evidence, scheduler and product integration | One owner, database and deployment revision. No user directory or global admin API. |

Existing deployment tooling renders the router and instances from reviewed configuration. It stays outside the request path. A Unix assistant can use its owner's normal ARC and Git permissions. Never mount a Unix home in a controller.

## Current constraints

- [Production](https://github.com/scrungus/arc/blob/692ba8b/docs/controller-production.md) trusts private network membership. The ingress targets the controller directly. The chart's `private-controller` policy allows Traefik when private ingress is enabled and denies all ingress otherwise.
- [server.py](https://github.com/scrungus/arc/blob/692ba8b/arc_lab/controller/server.py) checks Host, Origin and control headers. The [dashboard](https://github.com/scrungus/arc/blob/692ba8b/frontend/src/App.svelte) uses root-relative requests and browser storage. Proxying the entire site preserves these URLs.
- [live.py](https://github.com/scrungus/arc/blob/692ba8b/arc_lab/controller/live.py) and [resources.py](https://github.com/scrungus/arc/blob/692ba8b/arc_lab/controller/resources.py) assume fixed dispatch destinations. The chart also embeds scheduler identities, namespace selectors and cluster-wide policy names. Changing the Helm release name alone leaves those dependencies in place.

## Identity and deployment contract

Kanidm owns sign-in and application grants. The owner uses `accounts.lab` to grant ARC during enrollment. At the baseline the console only creates people and its app list excludes ARC. Add the ARC option to the existing enrollment flow. Existing people need a separate grant through Kanidm until the console supports edits. No Linux access, GitHub account or Codex login is implied by membership.

Keep one operator-reviewed deployment map. Example values below are synthetic. Resolve the subject from the **ARC client's** verified identity. Never assume another client's subject, a directory UUID, email, display name or Unix login is interchangeable with it.

```yaml
issuer: https://auth.lab/oauth2/openid/arc
admin: owner
deployments:
  owner: {subject: "00000000-0000-4000-8000-000000000001", ready: true}
  alice: {subject: "00000000-0000-4000-8000-000000000002", ready: true}
  bob: {subject: "00000000-0000-4000-8000-000000000003", ready: false}
```

- Bind by exact verified `(iss, sub)` to one immutable deployment ID. A rename preserves data. A new person with the old name inherits nothing. For first binding, an entitled unmapped user sees a pending page. Record the verified subject in a restricted operator enrollment log using a correlation ID. Verify the person independently before committing the binding to protected configuration. Never auto-claim existing data.
- Reject duplicate keys or subjects, missing or unready admin, unknown fields, empty subjects and derived name collisions. Use `^[a-z][a-z0-9]{0,23}$` for deployment IDs. Do not recycle IDs. A readiness flag controls routing only. It cannot grant access.
- Derive destinations once in the deployment renderer. Project the subject map and credentials only to the router. Give instances only their own settings. Keep real bindings and secrets out of source control. The sole admin manages main and deployment policy outside the dashboard. No impersonation or account switcher.

| Derived value | Existing admin | Regular user `alice` |
| --- | --- | --- |
| ARC branch | `main` | `users/alice` |
| Controller namespace | `arc-controller` | `arc-alice-controller` |
| Inference namespace | `arc-inference` | `arc-alice-inference` |
| Evaluation namespace | `arc-evaluation` | `arc-alice-evaluation` |
| HTTP upstream | `arc-controller.arc-controller.svc:8080` | `arc-controller.arc-alice-controller.svc:8080` |

### Kanidm integration

- Register one confidential [Kanidm OIDC client](https://kanidm.github.io/kanidm/stable/integrations/oauth2.html) named `arc`. Pin issuer `https://auth.lab/oauth2/openid/arc`, audience `arc`, exact callback `https://arc.lab/_arc/callback` and the private CA. Use discovery from that issuer, authorization code with PKCE S256, single-use state and nonce bound to the initiating browser, and a maintained [OIDC library](https://openid.net/specs/openid-connect-core-1_0.html). Reject replay, mismatched issuer, audience, nonce, signature, expiry, subject or callback. Redirect only to local `/`. Never log callback queries, cookies, codes or tokens.
- Require `arc_users` for the openid scope, including the owner. Map membership to the ARC client's `lab_access` array. Require `arc_users` there. Require both `arc_admins` and the pinned owner subject for the existing main deployment. Never delegate admin membership through accounts.lab. Deny mismatched admin grants and report them to the operator. Test the actual claim shape before cutover.
- Add the `arc` directory grant to `lab_services` for eligible users. The directory link is for discovery only. Follow the existing delegated `accounts_arc_users` child group pattern for regular grants. ARC never receives the accounts worker token, directory write permissions or another client's secret.
- Keep authorization codes and tokens server-side. For v1 expire sessions at the earliest of access token expiry, ID token expiry and five minutes from ARC session issuance. Do a fresh authorization flow to renew access, using existing Kanidm SSO where available. No refresh-token store. Check entitlement on each new authorization. Confirm removal takes effect on a fresh grant in staging, including with an existing SSO session. Do not claim instant revocation from token expiry alone. For urgent revocation disable the route and evict sessions immediately. Fail closed if reauthorization fails.
- Logout ends the ARC session only. Access removal blocks dashboard access independently of running Jobs. To suspend computation, separately drain dispatch and revoke release rights. Preserve campaign data and credentials for reviewed recovery or explicit removal.

## Router contract

```text
browser → https://arc.lab → private Traefik ingress → arc-router
                                                       └─ session → account → controller Service
```

Run one router replica in a platform namespace. Use an established HTTP reverse proxy and session library. In-memory sessions are sufficient. Restarting or replacing the router signs everyone out without stopping campaigns. Apply mapping changes by replacing the router with no old replica left serving. A failed configuration must never enable a direct dashboard fallback.

| Request | Result |
| --- | --- |
| GET `/_arc/login` | Start OIDC and redirect to Kanidm. No password form. |
| GET `/_arc/callback` | Consume the pending login exactly once, exchange the code, validate claims and rotate the session. Redirect to `/` only after authorization. |
| GET `/_arc/session` | Return the caller's ID and session-specific write token, or 401. Never enumerate users. |
| POST `/_arc/logout` | Validate write token and origin, revoke session, expire cookie, clear site data and return 204. |
| Other `/_arc/*` | Return 404. Reserve the prefix before proxying. |
| Other requests | Redirect unauthenticated HTML navigation to login. Return 401 for unauthenticated API calls, 403 for missing entitlement, a pending page (API 409) for an entitled user without a ready binding and 503 for an unavailable assigned instance. Never retry writes against another instance. |

- Use a random opaque [session cookie](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) named `__Host-arc`, Secure, HttpOnly, SameSite=Lax, Path=/, no Domain. Apply the OIDC expiry bound above. Close active streams on expiry or revocation. Resolve the account on every request. Never accept an upstream, namespace or account override from the browser.
- Keep `Host: arc.lab` and `ARC_ORIGIN=https://arc.lab`. Validate the incoming Host and require the actual `Origin: https://arc.lab` on writes. Preserve the existing JSON content type, body limits and `X-ARC-Control: 1` checks. Never synthesize missing browser security headers. Strip cookies, authorization, forwarding and identity headers before proxying. Drop upstream Set-Cookie. Keep probes internal.
- Proxy assets, paths, queries, status and response bodies unchanged. Disable shared caches and use no-store for private responses. Add a dashboard account label and logout control. Fetch the write token once on page load, keep it in memory and attach it as `X-ARC-CSRF` to every write. Use `X-ARC-Upstream` for the independent per-instance secret. Reject a token from another session. On expiry or 401 clear the workspace and offer sign-in. Preserve unsaved changes only in memory for the same verified owner. Never replay a pending action after login.
- Keep standalone development and fixtures usable without the router. Enable session integration explicitly in routed releases. Migrate the existing admin frontend before enforcing the write token.

**Browser limitation.** A single origin shares [browser storage](https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Same-origin_policy). A stale-tab token check prevents accidental writes after login changes. It cannot isolate arbitrary JavaScript running on the same origin. Require separate browser profiles for different owners, prohibit service workers and keep privileged administration outside the dashboard. If shared browsers or hostile branches become requirements, keep the login entry point and move dashboards to separate origins before admitting those users.

## Deployment contract

1. **Platform resources.** Own the sole ingress, certificate, private network restriction, router and cluster-scoped admission policies centrally. Remove direct dashboard ingress. Add a routed chart mode permitting port 8080 only from the router namespace and pod selector together. Preserve health probes. Disable any alternate dashboard listener. Test access from Unix users on the node because [NetworkPolicy alone has node traffic exceptions](https://kubernetes.io/docs/concepts/services-networking/network-policies/). Require a per-instance router-to-controller credential for routed dashboard paths, including assets. Strip any client copy and inject the assigned secret at the proxy. Exempt only internal health probes. Rotate independently.
2. **Instance resources.** Render the three existing workload roles per account. Reuse the chart's namespaced `arc-state` PostgreSQL cluster, dedicated database credentials and one scheduler. Give each owner independent claims, profile lock, transfer credentials, Git keys, evidence, backups and resource limits. Never copy administrator data, product grants or proposal credentials into a new instance.
3. **Dispatch.** Supply `ARC_INFERENCE_NAMESPACE` and `ARC_EVALUATION_NAMESPACE` to runtime dispatch and resource validation from the same rendered values. Preserve existing standalone defaults. Update provider DNS aliases, transfer rules, role bindings, namespace guards and admission expressions together. Authorize each scheduler only in its own destinations. Enforce CPU-only regular workloads initially through policy and permissions, including denial of `gpu-batch`. Preserve current admin GPU access.
4. **Containment.** Enforce allowed images, sandbox profiles, quotas, storage limits and default-deny networking with explicit runtime exceptions. A personal branch cannot grant itself mounts, other namespaces, a privileged runner or access to cluster policy. Test negative cases against the cluster, not just rendered YAML.
5. **Product ownership.** Keep the existing [single writer per product](https://github.com/scrungus/arc/blob/692ba8b/arc_lab/controller/repository.py). Reject duplicate enrollment of the same writable remote and research ref across instances in reviewed deployment configuration. Use separate writable product forks when researching the same upstream. This does not change the shared ARC source repository.

## First visit and Codex connection

Open an empty dashboard even when Codex is disconnected. Show the owner, running revision and **Connect Codex**. Campaign history remains readable. Block subscription dispatch until connected. Product enrollment, spending and first-run approvals remain independent.

The instance owns this flow. Use its existing scheduler, a short-lived pinned login Job in its inference namespace and the dedicated subscription profile. Reuse authenticated transfer for ephemeral progress. Keep codes out of Job arguments, logs, Git, evidence and database rows. The router only forwards requests. Add the following JSON routes to the controller's explicit allowlist with the same write protections as existing actions.

| Endpoint | Contract |
| --- | --- |
| GET `/codex/status` | Return disconnected, connecting, connected or error and a safe reason. No secrets. |
| POST `/codex/connect` | Acquire the profile lock or return 409 if busy. Return 202 with an opaque attempt handle. |
| POST `/codex/progress` | Require the handle. Return pending, verification URL and user code when ready, or terminal state. Use no-store. |
| POST `/codex/cancel` | Cancel the matching attempt, clear ephemeral state and release the lock after the Job stops. |
| POST `/codex/disconnect` | Block new dispatch, drain active profile users, log out locally and clear credentials. Do not delete campaigns. |

Use the pinned Codex app server over stdio. Verify `account/login/start` with `chatgptDeviceCode` and `account/login/completed` against the deployed binary. Use the returned [device login URL](https://developers.openai.com/codex/auth). Never ask for a ChatGPT password or return provider tokens. Keep the handle in page memory. Cancel abandoned attempts on timeout or controller restart. Fail closed on unsupported CLI, denied login, expired code or failed profile verification. Require a new attempt after failure.

After success, verify the profile in a fresh runtime with the [existing login probe](https://github.com/scrungus/arc/blob/692ba8b/arc_lab/controller/subscription.py). This confirms local session detection only. Test refresh and provider access separately without starting an unapproved paid turn. Preserve the administrator's existing connected profile.

## Source and deployment lifecycle

- **Enroll.** Verify the ARC grant and subject binding. Create the regular branch once from a tested main commit and render a pinned deployment with empty state. Verify readiness and network isolation before marking the binding ready. Reapplying the same record must never reset a branch, database or profile.
- **Customise.** Regular users edit and push their assigned branch. Verify repository permissions prevent writes to main, other branches and privileged workflows. If direct access cannot enforce those limits, keep repository write credentials with the operator and accept reviewed patches until scoped publication exists. Branch names alone confer no permissions.
- **Release.** For the pilot, reuse operator-controlled builds and explicit image pin updates. A push alone does not deploy. Build the selected branch revision without production secrets or privileged runner access. Record source commit and compatible image digests per instance. Keep the router and infrastructure on reviewed releases. Drain Jobs and stop the old scheduler before starting its replacement. Back up before migrations and restore compatible state if rollback requires it.
- **Reconcile.** Merge main into personal branches when ready. Bring reusable changes back by reviewed PR, selecting commits on a clean topic branch if necessary. Keep personal preferences out of shared defaults.
- **Disable.** Revoke ARC sessions and release access, stop dispatch, drain work and retain state for an explicit retention decision. Deletion is a separate operator action. No changes to Unix accounts or Telegram.

## Acceptance and rollout

1. **Router slice.** Run a local mock OIDC provider and two fake controllers under one test URL. Exercise login, assets, API reads and writes, expiry, logout, spoofed routing headers, wrong-session writes and an offline backend. Assert each upstream receives only its own requests and credential. Verify failures never reach main.
2. **Template slice.** Render admin and two regular accounts. Compare existing admin names, state and permissions. Check collisions, provider aliases, policy selectors, GPU denial and idempotent enrollment. Confirm invalid configuration fails before apply.
3. **Staging slice.** Run two synthetic instances with identical campaign names. Verify separate results, profiles, budgets and data after restart. Attempt direct node access, cross-account Job creation, mounts, transfer and database access. Deny all. Test real controller writes through the router and existing standalone fixtures.
4. **Onboarding and release.** Simulate successful, expired, cancelled and simultaneous logins. Verify disconnect affects only one user. Deploy and roll back a visible change for a regular account while the admin campaign continues. Verify disabling that user revokes access and preserves state.
5. **Cutover.** Back up the original deployment. Verify admin-only routing first, remove the direct route and check that existing history and profile remain intact. Enable the first regular user only after the isolation checks pass. On routing failure restore the previous router release or close ingress. Never restore unauthenticated dashboard access with regular users enrolled.

Before enabling real users, record evidence for the pinned CLI device flow, the cluster's isolation checks and repository write restrictions. These are implementation checks. This proposal grants no deployment or campaign authorization.

### Remaining acceptance checks

- [ ] Verify Codex sign-in, logout and session renewal with a real regular user.
- [x] Upgrade and roll back one personal deployment while confirming the owner's deployment remains available and unchanged.
- [ ] Verify end-to-end execution of a personal campaign after separate first-run approval.

On 2026-12-24 the disposable profile completed Kanidm login, isolated handoff, device challenge cancellation, suspension, restoration and fresh login. Config 448376d deployed ARC b87e309 to that stack alone. Config 4688443 restored the original heading and image. The owner stayed at generation 30. The same PostgreSQL pod survived. Populated-history rollback was tested separately against disposable databases. See config docs/arc-0006-acceptance.md. No live inference or campaign publication occurred.

## Overnight implementation handoff

**Assignment when explicitly started.** Implement the offline portions of this proposal in both repositories. Work through code, tests and documentation, including runnable synthetic end-to-end evidence. Keep working across independent slices if a dependency is missing. Leave reviewable commits and report what remains. This is a build and test task. Live rollout requires a separate instruction.

### Start safely and resume reliably

1. Locate checkouts by Git remote. ARC is `scrungus/arc` and homelab configuration is `scrungus-homelab/config`. Read applicable AGENTS files. Use this supplied handoff as the authoritative revision. Record its SHA-256. The public proposal branch has older instructions and application code. Do not replace the supplied document with that copy. If a normal checkout is missing, use a fresh clone of the named remote in a user-owned task directory. Avoid unrelated validation worktrees. Never merge it into main to start implementation.
2. Fetch each current main and record both SHAs. Use a separate clean Git worktree in each repository based on its own `origin/main`, with local branch `work/arc-0006`. Reuse an existing task worktree only after verifying ownership and its commits. Preserve other sessions' changes. On resume inspect status, history and the last test report before continuing. Reconcile changes since the baseline against current code.
3. Use temporary state, loopback listeners, synthetic accounts, test certificates and fake provider endpoints. No live Kanidm mutations, real sign-ins, secrets, GitOps changes, cluster operations, campaigns, provider spend, host setup or Telegram changes. Do not revive the retired staging application. Keep production values, catalog approvals and image pins unchanged. Keep new routes and grants off by default. Commit locally after each passing slice. Leave publishing, merging and deployment for separate authorization.
4. Keep this handoff private. Keep homelab-specific implementation details in the private configuration repo. Use configurable issuer, groups, origins and synthetic examples in ARC. Keep a local progress log outside both trees with worktree paths, baseline SHAs, commits, commands, outcomes and next step. Do not log sensitive payloads. If one repository is unavailable, finish the other against the written contract. If time is limited, finish the first working vertical slice before expanding coverage.

### Work order

1. **Prove routing first.** In ARC create a separately runnable router with its own dependency lock, container build and tests. Keep identity code out of controller and worker images. Prefer a maintained OIDC client and reverse proxy library. Implement the contracts above. Start two loopback HTTP backends returning distinct owner markers, a disposable OIDC issuer with discovery and JWKS, and the real router. Automate code exchange, redirects, cookies, proxy reads and writes. No mock authentication switch in production.
2. **Connect the actual dashboard.** Update `arc_lab/controller/server.py`, `frontend/src/App.svelte`, `Header.svelte`, `operations.js` and all other write sites. Centralize session handling, preserve standalone fixtures and keep the account label independent of campaign data. Test two browser contexts, logout, denied/pending/offline states and expiry during an edit. Test direct controller requests without the routed credential. Strip the browser write token before forwarding. Keep router error pages independent of tenant JavaScript.
3. **Parameterise dispatch and render deployments.** Change ARC runtime and resource checks together. In the configuration repo read `helm/arc-controller/README.md`, `templates/{controller,ingress,database,provider,workspaces,evaluation,subscription,sandbox}.yaml` and `scripts/arc_release.py`. Implement opt-in rendering and synthetic values for owner plus two regular users. Separate shared policies from repeatable resources. Prove the default production render remains equivalent, no duplicate cluster-scoped resources appear, and a regular release cannot update admin pins. Supply an operator runbook for enrollment, disablement, upgrade and rollback.
4. **Integrate identity narrowly.** In the configuration repo follow `helm/coredns-config/README.md`. Prepare a test-only catalog overlay replacing the existing legacy record with the proposed record below. Render and validate in a temporary chart copy. Never bypass the fingerprint check. Include the owner review and single-record approval procedure in the cutover runbook. In `helm/identity/files/accounts/` inspect `accounts.py`, `server.py` and `app.js`. Add an opt-in regular ARC grant to the UI and worker allowlist together. Test delegated grant failure and rollback. Never allow `arc_admins` as an enrollment input. Document client, group, CA, Secret and directory mappings without creating them.
5. **Codex onboarding.** Inspect `arc_lab/controller/{subscription,live,transfer,volumes}.py`, runner profile locking and Job admission before editing. Implement the API, UI and constrained Job path with simulated device flow. Verify no other profile can be selected, no conflicting dispatch and no code persistence. If the transfer protocol cannot carry ephemeral login progress safely, leave live login disabled and document the missing contract. Do not weaken admission or substitute an interactive shell.
6. **Finish.** Add maintainers' instructions for reproducible local tests and a private deployment checklist. Keep public-facing examples synthetic. Run the checks below and review all changes for accidental secrets or live defaults. Document any unimplemented behavior precisely. Do not mark 0006 Done from an offline run.

Proposed catalog fixture in the configuration repository, subject to validation against the current chart. The router Service and Ingress must share this namespace.

```yaml
- {host: arc.lab, mode: oidc, client: arc, group: arc_users, grant: arc, namespace: arc-router, ingress: arc-dashboard, backend: arc-router, port: 8080}
```

### Reproducible checks

Use the current project prerequisites and isolated dependency environments. Record baseline failures separately. Provide a single documented offline command for the new router integration suite and another for the multi-account chart render. Add these to the appropriate repository's test entry points. From ARC on Linux run the following in a disposable shell.

```sh
export ARC_HOME="$(mktemp -d)"
python3 -B -m unittest discover -s tests -v
(cd frontend && npm ci && npm run check && npm test && npm run build && npm run test:browser)
git diff --check
```

From the configuration repository run the offline checks below. Review test prerequisites first. Do not run scripts that apply manifests or contact real infrastructure.

```sh
python3 -B tests/test_accounts.py
python3 -B tests/test_directory.py
python3 -B tests/test_service_catalog.py
python3 -B tests/test_arc_release.py
helm lint helm/coredns-config
helm template arc-controller helm/arc-controller -n arc-controller -f helm/arc-controller/production.yaml >/dev/null
git diff --check
```

| Scenario | Required offline evidence |
| --- | --- |
| Identity | Valid owner and regular logins reach different backends. Missing grant, fake admin, changed subject, wrong client, expired token and callback replay fail. Renaming a user preserves the binding. |
| Revocation | Advance a fake clock, remove the mock grant, repeat authorization and deny access. Verify logout, session eviction, provider outage, closed streams and no automatic retry of writes. |
| Isolation | Same campaign names return different data. Test mismatched router credentials, stale write tokens, upstream cookies, spoofed destination headers and redirect handling. No credential or code appears in logs. |
| Deployment | Diff default renders, check scheduler identities, namespace selectors, claims, transfer endpoints, per-user limits and absence of admin GPU or product permissions for regular users. |
| Recovery | Simulate a missing backend, failed login Job, restart during pairing, failed deployment and reapplying a binding. Preserve existing state and deny fallback to main. |

**Morning report.** Return each repository's base and final commit, worktree location, completed slices, passing and failing checks, skipped checks with reasons, exact commands to reproduce and the first remaining action. Separate simulated evidence from real-world checks. List required operator decisions and live validations without exposing secrets. If blocked, leave the safest runnable subset and identify the exact failing dependency.
