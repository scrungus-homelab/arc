# 0007 — Self-service ARC provisioning

**2026-12-26** Remaining acceptance work is tracked in [0017](0017-end-to-end-cleanup.md). The original design and rollout record follow.

**Status** In progress · **Date** 2026-12-24 · **Builds on** [0006](0006-multi-tenancy.md)

## Implementation record

The repository transfer and trusted workspace rollout are live. Accounts 6c9d8b2 supplies the ARC profile and inventory. ARC 408468c and dd6167b reconcile the profile and load personal routes. Config 62402b9 and 7e1a6d0 deploy the management service and router in their existing separate namespaces. A disposable profile created a stack with three namespaces and an empty dashboard through Kanidm. Withdrawal removed the route, scaled both services to zero and retained PostgreSQL. The pilot was then deleted. The owner retained three paused campaigns.

ARC 9a9d98c and 968529e with Config 41b4089 and 71329fa add the repository picker and profile branch creation. The App accepts installations on personal accounts. The organisation selected ARC alone. The existing Accounts observer and owner campaign deploy keys remain unchanged. GitHub metadata inspection succeeded from the source worker and revoked its temporary token. The personal installation and campaign write still need live verification.

Accounts 2088faf and ARC 4a9b017 with Config fd3aa5d and 2155e3b use the owner-confirmed GitHub ID from an issued invitation. Accounts owns the optional mapping. ARC reads it over the versioned mutual TLS inventory. Users skip GitHub account linking in ARC. In New campaign they can create a repository on GitHub and grant the GitHub App access to selected personal repositories. ARC matches installations by numeric account ID and displays the resulting metadata in the open draft. The repository list is ephemeral. Always recheck grants before Git operations.

The source worker requires a ready personal route, explicit profile membership, and an Accounts-confirmed GitHub ID in a fresh projection. Only the signer sees the GitHub App key. A branch is created once at the approved revision in github-source. A review or pending record in source_refs requires manual reconciliation before retry. Preserve the GitHub link database and key material independently. Disable createBranches to freeze new refs. Never reset existing branches as part of recovery.

ARC df11903 and config 93cea9b add isolated origins, reviewed personal upgrades, exclusive campaign enrollment and operator publication of exact accepted commits. See config docs/arc-personal.md. The 2026-12-24 disposable pilot used a confirmed GitHub ID, automatically received a branch and isolated dashboard, then passed the upgrade, rollback and suspension checks described in 0006. The previous session was rejected after restoration. The temporary association, account, branch and workloads were removed.

The GitHub picker correctly reported no personal installation. Live campaign acceptance needs a selected personal repository, reviewed policy, dedicated read-only key, real subscription and separate first-run approval. The publisher passed disposable Git and PostgreSQL tests. No product is enrolled. Direct human write access remains off. Use reviewed fork changes and trusted promotion while two-user branch isolation is unproven.

### Separate Accounts work

Accounts should record human grants by immutable GitHub user and repository IDs with a role and a reason. Verify account possession. Reconcile team membership independently of campaign publication. Preserve direct grants on profile removal and report inherited permissions. Never infer campaign access from the ARC profile.

Use a separate code App on selected repositories. Keep its key in trusted management. Bind each operation to a workspace, repository ID, allowed ref and purpose. A trusted publisher checks the current grant and expected tip before using a short-lived single-repo token. No tokens in tenant code or Jobs. Support personal ARC branches and product publication as separate operations. Keep one publishing campaign per product across all stacks, including the owner. Keep existing deploy keys until a reviewed migration and withdrawal rehearsal. Reject transfers, revoked grants, mismatched IDs and conflicting writers. Verify revocation, branch isolation and fresh grants with disposable repositories and two regular identities before rollout.

## Executive summary

Today, granting ARC in Accounts lets someone sign in, but an operator still has to create their deployment, bind their identity and arrange source access. Assigning one ARC profile should start all three tasks. The user should only need to complete account enrolment, select their repositories on GitHub and connect their own Codex subscription.

Homelab installs ARC once. Accounts manages who is entitled to use it. ARC provisions and maintains each stack, reports progress and suspends access when the entitlement disappears. The existing owner keeps the current data and follows `main`. Regular users start from the latest approved release and can customise their own branch.

The principal risk is letting a personal change affect another user through the browser, build system or cluster. Keep management code on an operator-approved release, isolate browser origins and validate each permission boundary before enabling personal builds. This revises 0006's assumptions about manual provisioning and shared browser origins. Its single-owner data model and campaign approval rules remain in force.

## What exists

These revisions describe the starting point. Paths and interfaces below the table are proposed unless identified as existing.

| Baseline | Existing capability | Gap |
| --- | --- | --- |
| [Accounts 1996c9c](https://github.com/scrungus-homelab/accounts/tree/1996c9c) | `app/policy.py` defines monitoring and operator profiles. The catalog enables an explicit ARC grant. `observer/observer.py` inspects GitHub access with read-only credentials. | No ARC profile, verified GitHub link or GitHub write automation. Invitations select applications and existing-user edits support profiles. |
| [ARC 2bed511](https://github.com/scrungus/arc/tree/2bed511) | [Router](https://github.com/scrungus/arc/blob/2bed511/router/main.go) verifies Kanidm login and uses a mounted route map. Unmapped users receive a temporary reference. [Controller](https://github.com/scrungus/arc/blob/2bed511/arc_lab/controller/server.py) supports isolated pairing with personal scheduling disabled. | No durable account reconciliation or automatic route publication. Personal Codex completion and renewal still need live validation. |
| [Configuration 358238d](https://github.com/scrungus-homelab/config/tree/358238d) | `scripts/arc_fleet.py`, `scripts/arc_transfer_ca.py` and `helm/arc-{controller,router}` render independent stacks, certificates and routes. | An operator supplies identities, pins and readiness. The production route serves only the owner. |

The owner rollout verified real SSO, existing history and logout. Two synthetic stacks exercised isolation and rollback. A real second user completing the whole journey remains the acceptance test.

## User experience

For example, an administrator invites **Alex** in Accounts and selects **ARC**. The same profile is available when editing an existing account.

1. Accounts shows the effective access and its sources before confirmation. It grants ordinary ARC membership and records the request for personal source access. Linux, Telegram, organisation administration and ARC administration remain independent.
2. ARC discovers the entitlement, allocates a permanent ID and prepares an empty stack. Alex can visit `arc.lab` immediately. The trusted router shows progress, including any action required.
3. Alex verifies a GitHub account. ARC creates `users/alex` at the approved commit and arranges access to that branch. An outstanding GitHub invitation appears as a separate step. A GitHub outage delays customisation while the approved base stack remains usable.
4. On the first verified ARC login, the router binds Alex to the prepared stack and redirects to its isolated origin. Alex connects Codex through the device flow. Credentials stay on Alex's profile volume.
5. Alex can edit ARC and deploy a tested revision independently. The dashboard starts empty. Running a campaign still requires a product binding, policy, budget and first-run approval.

The example assumes `alex` was available as a permanent ID. A rename preserves the branch, host, storage and stack. Reusing an account name never transfers them.

## Ownership and deployment

| Component | Owns | Permissions |
| --- | --- | --- |
| Accounts | Invitations, profile assignment, verified GitHub identity and access review | Its existing delegated groups and a narrowly scoped identity-link flow |
| Homelab configuration | Installation, DNS, TLS, registry, cluster policy and management release pins | Operator-controlled infrastructure and bootstrap credentials |
| ARC router | Login, session expiry, pending page, origin checks and routing | Read-only route projection and upstream authentication. No Kubernetes writer or GitHub key |
| ARC provisioner | Desired state, stack reconciliation, branch lifecycle, release selection and readiness | Read-only entitlement inventory, constrained stack creation and a scoped GitHub integration |
| Personal stack | One user's dashboard, data, Codex connection and campaign execution | Its own database, profile and approved workload permissions |

Package the router and provisioner as separate Deployments in `arc-management`. Keep their service accounts, network access and secrets separate. Move the reusable fleet renderer, certificate generation and stack charts into ARC under `provisioner/` and `deploy/`. Leave site values and the trusted installation in config. Publish versioned charts from reviewed source. Argo owns management and platform policy. The provisioner owns generated personal resources. Never let both reconcile the same object.

Each stack has three namespaces. These already encode distinct admission, network, quota and credential rules.

| Example namespace | Contents | Isolation requirement |
| --- | --- | --- |
| `arc-alex-controller` | Dashboard, scheduler, PostgreSQL | Accept only authenticated router traffic. Scope the scheduler to Alex's Jobs. |
| `arc-alex-inference` | Codex profile, login and worker Jobs | Limit external access and profile mounts to approved runtimes. |
| `arc-alex-evaluation` | Grading Jobs and candidate workspaces | Deny general network access and exclude Codex, database and Git credentials. |

Preserve the owner's existing namespace names, claims, routes and data. Import that mapping as a protected record outside regular reconciliation. A missing owner grant closes access and alerts the operator. It must never trigger automatic replacement, reassignment or deletion.

Install cluster-wide admission rules from trusted configuration. Adapt today's per-stack rules to validate against protected namespace labels and approved pins, or have the platform apply reviewed per-stack bindings. Before permitting automated creation, prove that the provisioner cannot modify policy, label an unrelated namespace, escalate RBAC or access unrelated Secrets. Kubernetes namespace creation needs cluster-level controls. A naming convention alone cannot enforce this. Keep the operator path until the negative tests pass.

## Identity and reconciliation

Add `profile_arc` to Accounts and a delegated `accounts_profile_arc` child of `arc_users`. Preserve existing explicit `accounts_arc_users` grants. Show both sources in access review. Reconcile stack access from effective `arc_users` membership. Personal GitHub access additionally requires the ARC profile and a verified identity. Removing one source must preserve any remaining grant. Never delegate `arc_admins`.

Use a complete read-only Kanidm inventory and a narrow Accounts projection for verified GitHub links and profile state. Identify a GitHub account by its verified numeric ID. Reject duplicate links, require fresh authentication for changes and revoke the previous managed grant before relinking. Accounts can read provisioner status without receiving deployment credentials. Begin with polling every 30 seconds and a single writer. No queue or webhook is required for the first release.

Persist a small management registry outside all tenant databases. Each record needs the immutable directory ID, permanent stack ID, verified ARC issuer and subject when known, GitHub account ID, desired and observed generation, resource ownership identifiers, branch, approved and running revisions, readiness and last sanitised error. Store secret references only. Enforce uniqueness transactionally. Back up this registry with the bindings and restore it before resuming reconciliation.

**Identity binding is a release gate.** Directory membership can prepare resources before login. Use an immutable directory identifier in a verified ARC-specific claim to join the login to that record, then pin the verified issuer and subject. Prove the mapping with real ordinary and owner logins first. If Kanidm cannot supply a trustworthy join, use an operator-verified one-time association and keep automatic binding disabled. Never match on email, username, another client's subject or an unverified browser parameter.

| Observation | Reconciliation action |
| --- | --- |
| New effective grant | Reserve the ID once, persist intent and create the stack from approved pins. |
| Partial creation or restart | Read back owned resources and resume missing steps. Stop on an unexpected UID, branch or conflicting binding. |
| Stack ready and identity verified | Check database, controller, isolation and upstream authentication. Publish the complete validated route set atomically. |
| Build, rollout or GitHub failure | Keep the last healthy release and report the failed step with bounded retries. Never reset an existing branch. |
| Inventory timeout or incomplete page | Preserve resources, block new grants and alert. Fail closed on stale authorisation after the defined freshness limit. |
| Confirmed loss of access or suspension | Withdraw the route and active sessions, stop dispatch, drain Jobs and suspend workloads. Revoke managed source permissions and pending invitations. Retain data. |
| Explicit restoration | Revalidate identity, permissions and pins. Reuse the existing stack and branch. Leave campaigns paused. |
| Account deletion | Retain a tombstone and recovery assets. Require a separate reviewed deletion decision. |

Serialise changes per stack and recheck the desired generation before exposing any route or GitHub grant. Record transitions without tokens, device codes or callback queries. Distinguish workspace readiness, GitHub access and Codex connection in the UI. An unconnected user must be able to reach onboarding.

## Routing and browser isolation

Keep `arc.lab` as the single entry point and Kanidm callback. Use a separate origin per regular stack, for example `alex.arc.lab`, with private DNS and TLS. Keep the existing owner origin during migration. Validate the host against the signed-in user's active binding on every request. Refuse unknown hosts, disabled stacks and crossed identities.

Use a short-lived, single-use handoff bound to the exact destination and browser login. Exchange it at a trusted router endpoint before personal code runs. Issue Secure, HttpOnly, host-only cookies with the `__Host-` prefix. Keep codes out of URLs and logs. Enforce exact Origin and CSRF checks on writes, reject cross-origin reads and prevent service workers from intercepting the handoff. Never forward platform cookies or identity tokens upstream.

Replace the temporary enrollment file and static route map with a versioned, read-only projection. Validate the entire snapshot before swapping it. Withdrawn bindings must invalidate sessions and close streams without restarting unrelated users. On failed refresh allow existing sessions only until the earlier of token expiry or five minutes since the last verified snapshot. Deny new sessions while stale. Never route an error to the owner.

## GitHub and personal releases

Plan to transfer `scrungus/arc` to `scrungus-homelab/arc`, retaining public visibility unless separately changed. Inventory remotes, existing collaborators, deploy keys, installed apps, Actions permissions, runners, secrets and publishing integrations. Update config's `scripts/arc_release.py` and `scripts/private_images.py`, documentation and build references. Verify the repository ID, protected refs, CI and a no-deploy release build after transfer before granting access.

Keep organisation base permissions at none. Use a separate GitHub App installation scoped to ARC for writes. Keep the existing Accounts observer read-only. Track invitations and memberships created by ARC so withdrawal preserves independent access. Public source and existing clones remain readable after revocation.

**Prove branch isolation before granting repository write access.** Test with two regular accounts. Each must be unable to change the other's refs, create arbitrary branches or tags, modify trusted workflows, bypass review, publish trusted images or run code on privileged runners. Team membership alone does not enforce branch ownership. If GitHub cannot enforce these constraints, keep the central branches writable only by the trusted App and accept reviewed changes from forks. Report the restriction in Accounts.

Build personal commits in isolated, disposable runners without cluster credentials, deployment keys or management secrets. A trusted publisher verifies the repository, ref, commit, build result and image provenance. Only the selected stack's release and image digests may vary. Personal source cannot supply Helm values, policies, management images or deployment scripts. Keep Codex credential handling in an approved runtime. Explain to users which of their own data and credentials customised code can access.

Drain the affected stack before an upgrade. Check schema compatibility and back up state. Promote only after health and isolation checks. Restore compatible pins on failure or use a coordinated restore for incompatible state. Keep the owner and other stacks running. Reconcile changes back into `main` through reviewed pull requests.

## Migration and acceptance

1. **Adopt the existing installation.** Render old and new charts against identical inputs. Compare routing, service identities, policies, storage and pins. Run the provisioner in observation mode. Require zero proposed owner changes. Migrate the router separately with one active ingress and a tested authenticated rollback.
2. **Wire Accounts.** Exercise invitations, edits, explicit plus inherited grants, rename, duplicate links, suspension and restoration in disposable Kanidm. Prove the worker cannot grant administration. Verify GitHub access independently in a test repository before transferring ARC.
3. **Provision two synthetic stacks.** Interrupt every creation step, replay events and simulate partial inventory. Confirm idempotency, quota enforcement, independent backups and denial of crossed credentials, mounts, Jobs and routes. Restore the registry without creating replacement stacks.
4. **Exercise the browser boundary.** Test real SSO, two simultaneous users, stale tabs, handoff replay, malicious personal JavaScript, revocation and long-lived streams. Verify no session, storage, campaign data or writable credentials cross origins.
5. **Pilot one regular user.** Assign only the profile. Require no manual Kubernetes, branch or route edits. Verify personal Codex completion, fresh probe, logout, renewal and redaction. Upgrade and roll back a visible personal change while the owner remains available. Suspend and restore the same stack with its history intact.
6. **Enable personal scheduling separately.** Verify approved product repositories, evaluator isolation, budget enforcement and recovery first. Keep scheduling disabled until the dispatch gate passes. Profile assignment never starts a campaign.

If reconciliation fails, freeze writes, retain all resources and restore the last verified route projection after checking current grants. Close uncertain routes. Never restore direct unauthenticated ingress. Repository transfer, live access changes, deployment and campaign execution require their own authorisation.

## First independently testable slice

Start in ARC with a pure reconciliation planner and synthetic fixtures. Use the current fleet renderer as the comparison target. Inputs are a complete or incomplete directory snapshot, profile and GitHub link facts, the previous registry and observed resources. Output an ordered plan with stable operation IDs, dependencies and reasons. Do not connect to Kanidm, GitHub or Kubernetes.

Add tests in `tests/test_provisioner.py` and run `python3 -B -m unittest discover -s tests -p 'test_provisioner.py'`. Demonstrate that the owner is unchanged, a new profile produces exactly one stack, replay after success produces no writes, a missing link delays only source access, rename preserves identity, a collision blocks adoption, incomplete inventory never deprovisions anyone and confirmed suspension withdraws access before stopping workloads. Existing charts, production pins and routes must remain unchanged.

## Operating the trusted release

Check the ARC inventory on Accounts, the requested and ready counts in the provisioner log and the arc-personal ApplicationSet conditions. A running stack needs both immutable credential creation and a ready controller. Allow for a 30-second inventory interval, Argo reconciliation and projected Secret propagation. Personal routes expire after five minutes without a fresh projection. A directory outage can leave workloads running. Check suspension directly before maintenance. Keep the owner binding static.

For recovery, preserve a consistent SQLite backup of /state/registry.db with the encrypted envelopes, separately from the recovery key. The management CMS archive contains arc-writer, both arc-inventory Secrets and arc-generator-auth. It excludes registry data, user PVCs and PostgreSQL. Reapply the Argo secret label app.kubernetes.io/part-of=argocd during restoration. Restore matching keys and database before bringing the writer up. Check owner identity, inventory freshness and immutable Secret matches before enabling routes. Do not recreate existing key material on a mismatch.

Inventory leaf certificates renew automatically through cert-manager. The pinned CA roots require coordinated operator rollover before expiry using config scripts/arc_inventory_trust.py. Verify reconciliation after trust changes. Personal transport certificates rotate through immutable versions 45 days before expiry. Scheduled registry backups were excluded by owner decision.
