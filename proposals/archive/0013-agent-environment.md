# 0013 — Campaign secrets as agent environment variables

**Status** Done · **Recorded** 2026-12-25 · **Baseline** ARC [2db9853](https://github.com/scrungus-homelab/arc/tree/2db9853)

## Completion record

[ARC 1703647](https://github.com/scrungus-homelab/arc/commit/170364788cf4e2e5546ad18e1b047e0060bc9a29) · [Rollout a88cf78](https://github.com/scrungus-homelab/config/commit/a88cf7806703bf52c3ad56424f5aa724154220cb)

The dashboard exposes workspace Secrets and an Agent environment section in New campaign and Configure. Research processes receive the selected values at launch. The Codex network proxy enforces exact host selections. The existing workspace proxy verifies signed, short-lived host grants for external connections on port 443. Its default login destinations are unchanged.

The shipped revocation flow requires pausing and draining before changing grants. Unbind a key from all campaigns before replacement or deletion. For immediate containment revoke it with the service provider. ARC does not kill an active turn on a secret edit. See the [operating guide](https://github.com/scrungus-homelab/arc/blob/170364788cf4e2e5546ad18e1b047e0060bc9a29/docs/campaign-onboarding.md#agent-environment).

Validation covered 409 Linux tests, 21 frontend unit tests, nine browser tests, both pinned Codex launchers with a synthetic service, server-side deployment checks and rolled-back database checks in three live workspaces. No real campaign ran during validation.

## Original proposal

**Decision requested** Let workspace owners share saved secrets with individual campaigns and separately allow the external hosts those campaigns need.

## Executive summary

A user saves an API key once, selects it for a campaign and lets agents use ordinary programs that read it from the environment. Both the mastermind and workers can read the full value. Any code they run can copy it, including code from the repository. Show that consequence before granting access. Keep network access closed unless the owner explicitly selects a destination.

## Current behaviour and problem

At the baseline, [session.py](https://github.com/scrungus-homelab/arc/blob/2db9853/arc_lab/controller/session.py) sets a fixed environment and checks that shell commands cannot open an IPv4 socket. [The subscription proxy](https://github.com/scrungus-homelab/arc/blob/2db9853/arc_lab/controller/proxy.py) serves Codex traffic. Adding an environment variable alone would still leave external APIs unreachable. [Campaign chat](https://github.com/scrungus-homelab/arc/blob/2db9853/arc_lab/controller/chat_session.py) disables shell execution.

## Goals and non-goals

Support named key/value pairs for shell-capable campaign agents. Keep chat, evaluators, Telegram, login and Git services outside the grant. Exclude secret lookup tools, automatic header injection, repository-managed grants and workspace-wide defaults.

## Proposed design and worked example

All interfaces below are proposed. The example uses a fictional service.

1. In **Settings → Secrets**, save `WEATHER_API_KEY` and a masked value. After saving, show the name, last change, campaigns using it and actions to replace or delete. Never return the saved value to the browser.
2. In **New campaign** or **Configure**, expand **Agent environment**. Select saved names or add one inline. Start with nothing selected. Show **Agents and programs they run can read and share these values. Only grant keys you trust this campaign to use.**
3. For this example, allow `api.weather.example` under **External access**. Show the effective hosts and variable names together before saving. Neither setting implies the other.
4. The agent sees the available names in its instructions. Its Python program reads `os.environ["WEATHER_API_KEY"]` and makes its own HTTPS request. Other campaigns receive nothing. The product needs no ARC-specific client.

## Interfaces, data ownership and trust boundaries

- ARC owns a workspace-scoped secret store and campaign bindings. Use immutable secret IDs, unique names per workspace and increasing versions. Encrypt values using an established authenticated encryption library, binding workspace, ID, name and version as associated data. Provision a separate versioned key for each workspace outside the database and editable campaign code. Infrastructure owns key delivery. Never grant agents Kubernetes Secret access.
- Require an authenticated owner and server-side workspace checks on every operation. Protect mutations against cross-site requests, disable caching and exclude request bodies from logs. List metadata only. Audit actor, action, IDs, version and time. Reject stale edits and cross-workspace references. Agent tools cannot edit grants.
- Accept uppercase names matching `[A-Z][A-Z0-9_]{0,63}` and nonempty literal UTF-8 values up to 8 KiB without NUL. Reject collisions with the launch environment, shell startup controls and runtime configuration, including `PATH`, `BASH_ENV`, `ENV`, `LD_*`, `PYTHON*`, `NODE_OPTIONS`, `GIT_*`, `ARC_*`, `CODEX_*`, `OPENAI_*` and proxy settings. Never evaluate values as shell text.
- At dispatch, bind the operation to the workspace, campaign, role and current grant versions. Recheck before launch. Send values only in memory over an authenticated operation-scoped channel. Keep them out of durable operation packets, job manifests, command lines, generated prompts, traces and replay. Build a fresh environment per execution. Never modify global process state. Isolate helper processes and discard the session before switching grants or campaigns.
- Check both the CLI and [app-server](https://github.com/scrungus-homelab/arc/blob/2db9853/arc_lab/controller/codex_server.py) paths. Explicitly pass selected names through shell filtering. Reject unsupported launchers before spending tokens. Scrub exact values from captured output before storage or display. An agent can still encode, transmit or commit a value. Treat each grant as disclosure.
- For external access, infrastructure supplies a separate campaign-scoped HTTPS proxy. Permit only exact approved DNS names on port 443. Validate resolved addresses at connection time and deny private, loopback, link-local, cluster and metadata destinations. Deny direct connections and unapproved tunnels. Keep the subscription proxy unchanged. Prove the sandbox can reach only the scoped proxy before enabling this option. Preserve the original socket denial for campaigns without hosts and for evaluators. A permitted service can receive any granted value.

## Failure modes, migration and rollback

Existing campaigns start with empty grants. Missing keys, stale versions or unavailable controls block affected launches with actionable errors naming the variable or host. Keep unrelated campaigns running.

On replacement, unbinding, host removal or deletion, invalidate queued grants, block new launches under old versions and terminate affected sessions and descendants. Show pending revocation until termination is confirmed. Reconcile in-flight work before retrying. Confirm deletion with the list of affected campaigns. Never silently resume a campaign with a required key missing. Recreating a name grants nothing. Rotate at the provider if a value may have escaped.

To roll back, disable new grants and dispatch for affected campaigns, drain their processes and remove proxy access. Preserve encrypted records and bindings so older releases cannot silently run these campaigns without their controls.

## Alternatives and trade-offs

A request broker could conceal credentials from agents but would require a separate API for programs to use. Environment variables work with existing programs and intentionally expose credentials. Prefer narrowly scoped, revocable service keys.

## Open questions and decision record

2026-12-25 — The requested delivery mechanism is agent-readable environment variables only. Campaign-level selection and the separate host control are proposed defaults. The implementation must verify shell inheritance and network isolation before enabling either feature in production.

## Delivery milestones and acceptance tests

1. **First independent slice** — Use a disposable workspace and synthetic key. Implement save, list, replace, delete and campaign selection. Launch a shell under each supported agent role and verify the exact value using a pass/fail assertion. Keep outbound networking disabled. Confirm another campaign, another workspace, chat, helpers and evaluators receive nothing.
2. Test concurrent launches, process reuse, reserved names, literal special characters, stale dispatch, replacement and deletion mid-run. Scan browser responses, logs, database records, job specs, artifacts and replay for accidental plaintext using the synthetic value.
3. Add host access behind a separate switch. Use a mock HTTPS service to verify an authenticated call from the selected campaign. Test direct sockets, DNS changes, redirects to denied hosts, proxy outage and revocation. Repeat existing evaluator isolation and Codex login checks. Update the onboarding runbook before rollout.
