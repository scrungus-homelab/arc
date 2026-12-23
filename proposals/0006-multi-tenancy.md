# 0006 — Multi-tenancy with independently editable ARC deployments

**Status** Proposed · **Date** 2026-12-23 · **Baseline** ARC [692ba8b](https://github.com/scrungus/arc/tree/692ba8b), infrastructure `608a9cb`

**Decision requested** Approve one login router at `arc.lab` and one deployment per account on the existing K3s cluster. Start with the current administrator and one regular user.

## Executive summary

Everyone opens the same URL. After login, every request goes to the signed-in user's deployment. The administrator keeps the existing campaigns and runs `main`. Each regular user starts with an empty workspace, connects their own Codex account and can change the entire ARC application on `users/<id>` in the same repository.

The unit of isolation is a deployment. Reuse the current single-owner dashboard, scheduler and database schema. Add a router, a small account configuration and one repeatable deployment template. No shared campaign database, tenant columns, per-user DNS, extra cluster, registration portal or new provisioning service.

The pilot assumes trusted homelab users with separate browser profiles. An owner who edits ARC can access everything their deployment can access. Protect other accounts and the platform even if a controller changes. Do not offer this design to mutually untrusted customers.

## Three responsibilities

| Owner | Responsibility | Boundary |
| --- | --- | --- |
| Homelab | Unix accounts, homes, shell access and optional Telegram assistants | Separate work. No host provisioning, messaging integration or dependency on a running assistant in this proposal. |
| ARC Router | ARC login, sessions, enabled account lookup and routing | One operator-controlled release. No cluster write access, campaign logic or Codex credentials. |
| ARC instance | Dashboard, Codex connection, campaigns, evidence, scheduler and product integration | One owner, database and deployment revision. No user directory or global admin API. |

Existing deployment tooling renders the router and instances from reviewed configuration. It stays outside the request path. A Unix assistant can use its owner's normal ARC and Git permissions. Never mount a Unix home in a controller.

## Current constraints

- [Production](https://github.com/scrungus/arc/blob/692ba8b/docs/controller-production.md) trusts private network membership. The ingress targets the controller directly. The chart's `private-controller` policy allows Traefik when private ingress is enabled and denies all ingress otherwise.
- [server.py](https://github.com/scrungus/arc/blob/692ba8b/arc_lab/controller/server.py) checks Host, Origin and control headers. The [dashboard](https://github.com/scrungus/arc/blob/692ba8b/frontend/src/App.svelte) uses root-relative requests and browser storage. Proxying the entire site preserves these URLs.
- [live.py](https://github.com/scrungus/arc/blob/692ba8b/arc_lab/controller/live.py) and [resources.py](https://github.com/scrungus/arc/blob/692ba8b/arc_lab/controller/resources.py) assume fixed dispatch destinations. The chart also embeds scheduler identities, namespace selectors and cluster-wide policy names. Changing the Helm release name alone leaves those dependencies in place.

## Account contract

Maintain one private, operator-reviewed configuration. The following is illustrative. IDs are stable and independent of Unix names.

```yaml
admin: owner
users:
  owner: {enabled: true}
  alice: {enabled: true}
  bob: {enabled: false}
```

- Exactly one existing account is the administrator. Reject duplicate keys, an absent or disabled admin, unknown fields, invalid IDs and any derived name collisions before applying changes. Use `^[a-z][a-z0-9]{0,23}$` for new IDs. Never recycle an ID or silently change the admin mapping.
- Derive the following values once in the deployment renderer. Give the router only the enabled account map and its own authentication secrets. Each instance receives only its own settings. Keep actual users, password hashes, keys and release pins out of the ARC source tree.
- The administrator manages enrollment, limits, releases and main through existing operator permissions. Dashboard login always opens the caller's own instance. No impersonation, account switcher or privileged web console.

| Derived value | Existing admin | Regular user `alice` |
| --- | --- | --- |
| ARC branch | `main` | `users/alice` |
| Controller namespace | `arc-controller` | `arc-alice-controller` |
| Inference namespace | `arc-inference` | `arc-alice-inference` |
| Evaluation namespace | `arc-evaluation` | `arc-alice-evaluation` |
| HTTP upstream | `arc-controller.arc-controller.svc:8080` | `arc-controller.arc-alice-controller.svc:8080` |

**Login default for review.** Use ARC-local credentials for the pilot so a host login service is optional. An operator command reads a password from a protected prompt and stores an [Argon2id verifier](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) through an established library in a router-only Secret. Never reuse Unix passwords. Reset by replacing the verifier and invalidating sessions. If Unix sign-in is required later, replace credential verification with a trusted external identity adapter returning the same stable ID. Keep routing unchanged.

## Router contract

```text
browser → https://arc.lab → private Traefik ingress → arc-router
                                                       └─ session → account → controller Service
```

Run one router replica in a platform namespace. Use an established HTTP reverse proxy and session library. In-memory sessions are sufficient. Restarting or replacing the router signs everyone out without stopping campaigns. Apply account changes by replacing the router with no old replica left serving. A failed configuration must never enable a direct dashboard fallback.

| Request | Result |
| --- | --- |
| GET `/_arc/login` | Router-owned form with CSRF protection. |
| POST `/_arc/login` | Check origin and CSRF token, rate-limit by account and source, return a generic failure or rotate session and redirect to `/`. |
| GET `/_arc/session` | Return the caller's ID and session-specific write token, or 401. Never enumerate users. |
| POST `/_arc/logout` | Validate write token and origin, revoke session, expire cookie, clear site data and return 204. |
| Other `/_arc/*` | Return 404. Reserve the prefix before proxying. |
| Other requests | Redirect unauthenticated HTML navigation to login. Return 401 for unauthenticated API calls, 403 for disabled accounts and 503 for an unavailable assigned instance. Never retry writes against another instance. |

- Use a random opaque [session cookie](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) named `__Host-arc`, Secure, HttpOnly, SameSite=Lax, Path=/, no Domain. Pilot defaults are 30 minutes idle and 12 hours absolute. Close active streams on expiry or revocation. Resolve the account on every request. Never accept an upstream, namespace or account override from the browser.
- Keep `Host: arc.lab` and `ARC_ORIGIN=https://arc.lab`. Validate the incoming Host and require the actual `Origin: https://arc.lab` on writes. Preserve the existing JSON content type, body limits and `X-ARC-Control: 1` checks. Never synthesize missing browser security headers. Strip cookies, authorization, forwarding and identity headers before proxying. Drop upstream Set-Cookie. Keep probes internal.
- Proxy assets, paths, queries, status and response bodies unchanged. Disable shared caches and use no-store for private responses. Add a dashboard account label and logout control. Fetch the write token once on page load, keep it in memory and attach it to every write. Reject a token from another session. On session change or 401 clear the rendered workspace and reload. Never replay a pending action after login.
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

- **Enroll.** Validate the account record. Create the regular branch once from a tested main commit and render a pinned deployment with empty state. Verify readiness and network isolation before enabling login. Reapplying the same record must never reset a branch, database or profile.
- **Customise.** Regular users edit and push their assigned branch. Verify repository permissions prevent writes to main, other branches and privileged workflows. If direct access cannot enforce those limits, keep repository write credentials with the operator and accept reviewed patches until scoped publication exists. Branch names alone confer no permissions.
- **Release.** For the pilot, reuse operator-controlled builds and explicit image pin updates. A push alone does not deploy. Build the selected branch revision without production secrets or privileged runner access. Record source commit and compatible image digests per instance. Keep the router and infrastructure on reviewed releases. Drain Jobs and stop the old scheduler before starting its replacement. Back up before migrations and restore compatible state if rollback requires it.
- **Reconcile.** Merge main into personal branches when ready. Bring reusable changes back by reviewed PR, selecting commits on a clean topic branch if necessary. Keep personal preferences out of shared defaults.
- **Disable.** Revoke ARC sessions and release access, stop dispatch, drain work and retain state for an explicit retention decision. Deletion is a separate operator action. No changes to Unix accounts or Telegram.

## Acceptance and rollout

1. **Router slice.** Run two fake controllers under one test URL. Exercise login, assets, API reads and writes, expiry, logout, spoofed routing headers, wrong-session writes and an offline backend. Assert each upstream receives only its own requests and credential. Verify failures never reach main.
2. **Template slice.** Render admin and two regular accounts. Compare existing admin names, state and permissions. Check collisions, provider aliases, policy selectors, GPU denial and idempotent enrollment. Confirm invalid configuration fails before apply.
3. **Staging slice.** Run two synthetic instances with identical campaign names. Verify separate results, profiles, budgets and data after restart. Attempt direct node access, cross-account Job creation, mounts, transfer and database access. Deny all. Test real controller writes through the router and existing standalone fixtures.
4. **Onboarding and release.** Simulate successful, expired, cancelled and simultaneous logins. Verify disconnect affects only one user. Deploy and roll back a visible change for a regular account while the admin campaign continues. Verify disabling that user revokes access and preserves state.
5. **Cutover.** Back up the original deployment. Verify admin-only routing first, remove the direct route and check that existing history and profile remain intact. Enable the first regular user only after the isolation checks pass. On routing failure restore the previous router release or close ingress. Never restore unauthenticated dashboard access with regular users enrolled.

Before enabling real users, record evidence for the pinned CLI device flow, the cluster's isolation checks and repository write restrictions. These are implementation checks. This proposal grants no deployment or campaign authorization.
