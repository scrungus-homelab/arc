# 0021 — Let campaign agents use private services directly

**Status** Deployed · owner workflow verification pending · **Date** 2026-12-27 · **Baseline** [4db7059](https://github.com/scrungus-homelab/arc/tree/4db7059)

**Decision** Give every campaign’s agent processes normal outbound connections to Tailscale peers using the existing homelab identity. Let the campaign choose its clients, data handling and evaluation method.

## Executive summary

An owner should be able to tell their Telegram assistant or campaign chat where data lives and what they want done with it. If the owner has already supplied credentials and access instructions, the agent should use them. It can inspect the service, install tools, write project code and verify access from the campaign environment. ARC provides connectivity, campaign secrets and a place to run that work. It does not need to understand the service.

The main risk is shared network identity. A service that trusts the homelab device alone will extend that trust to every campaign. Keep credentials scoped to each campaign and enforce permissions at the destination.

## What should happen

The following example uses fictional names. The owner tells their assistant in ordinary language:

> Connect the coastal campaign to the archive on storage.example.ts.net. Use the read-only account I saved earlier. Check research/dashboards/README.md, then use the latest verified run to fill gaps in the dashboard. Keep historical results separate from current observations.

1. Resolve the campaign through the caller’s authenticated workspace. Reuse earlier instructions and available files. If only the campaign name is ambiguous, ask for that name.
2. Check the campaign’s available secret names. Use existing grants. If the owner explicitly asks to use an existing private credential, transfer it through the account’s secret management path and bind it only to this campaign. A Telegram attachment that expired is different from a saved secret. Check before asking the owner for anything again.
3. Run the work inside the campaign. If the instructions identify a file share, the agent can choose a userspace client, read the requested file, inspect the archive layout and decide which files matter. If the service is a database or an unfamiliar API, it can choose a different client using the same network access.
4. Report what actually worked, including the verified path, relevant data coverage and any gaps. A successful connection alone proves neither data quality nor evaluator correctness.
5. Keep useful connection code, dependency declarations and instructions in the campaign project or environment. Future runs should need neither the original conversation nor repeated manual installs. Keep credentials out of Git.

No connection wizard, special Telegram command, prescribed attachment format, per-service ARC adapter or administrator-created filesystem mount is required.

## Implementation record

[Campaign shell](https://github.com/scrungus-homelab/arc/pull/54) and [project inputs](https://github.com/scrungus-homelab/arc/pull/55) implement the campaign path. The agent invokes `campaign.shell` for private network commands. This runs ordinary clients in a disposable instance of the campaign image. Codex’s built-in shell keeps its existing isolation. Pass inspected repository text files explicitly. Changes inside the disposable shell disappear on exit, so retain client code through the project workflow.

A protected grader can consume an optional read-only `protected/input`. The approved package pins `.arc/prepare.sh` by SHA-256 in its criteria. The producer has 20 seconds and a 4 MiB output limit. Larger data processing belongs in campaign work before the handoff. The grader receives neither the campaign credentials nor a network connection.

Release `4d4f1a1` passed 537 Linux tests. All three active deployments ran a staged client against synthetic tailnet services, verified a read, observed a refused write and received a UDP reply. A separate HTTP read verified the preparation transport. The offline grading test used a synthetic producer. A fresh process recovered a synthetic attachment with the Telegram retention patch.

Still to verify end to end with an owner is a real assistant request using a saved attachment and a granted credential through to the campaign result. No live model turn or owner dataset was used for these checks.

## Baseline before implementation

- The [shell sandbox](https://github.com/scrungus-homelab/arc/blob/4db7059/arc_lab/controller/session.py) and [CONNECT proxy](https://github.com/scrungus-homelab/arc/blob/4db7059/arc_lab/controller/proxy.py) restrict network access. Adding a DNS name to the public HTTPS list cannot make an ordinary file share client work.
- [Workspace secrets](https://github.com/scrungus-homelab/arc/blob/4db7059/arc_lab/controller/agent_env.py) are available to selected campaigns as environment variables. A workspace secret is not automatically shared across campaigns.
- [Campaign environments](archive/0015-campaign-environments.md) can persist supported dependencies across jobs. Some packages and native clients still need additional environment support.
- [Campaign chat](https://github.com/scrungus-homelab/arc/blob/4db7059/arc_lab/controller/chat_context.py) can inspect repository context. A chat reply and a command executed in a campaign job are different events. The personal assistant can forward campaign requests over the authenticated Unix channel.
- [Mounted graders](https://github.com/scrungus-homelab/arc/blob/4db7059/docs/projects.md#mounted-evaluator-isolation) have no network access. Preserve this integrity boundary and the owner’s existing scoring rules.

The earlier importer was [removed in #51](https://github.com/scrungus-homelab/arc/pull/51). This proposal replaces that design.

## Implementation

### 1. Provide network reachability once

Infrastructure should route outbound TCP and UDP from campaign agent processes through the host’s existing Tailscale connection. Prefer ordinary sockets so unmodified clients work. Support peer IPs and MagicDNS names, IPv4 and IPv6. No service port list, HTTP wrapper or per-campaign host registration. Leave the public internet policy unchanged.

Start with a Linux network namespace for agent commands. Carry permitted traffic across a virtual interface to host forwarding rules. Use the host’s current Tailscale peer map to maintain exact destination sets. Apply source NAT on the Tailscale interface so peers see the existing device. Resolve tailnet names through a scoped resolver. Keep node keys, the Tailscale control socket and network administration capabilities outside agent containers.

The implementation must cover the actual Codex command sandbox as well as Kubernetes egress. Verify the route from an ordinary command inside the live agent sandbox. A host test or a successful probe from the parent pod is insufficient. If the nested sandbox cannot use that route, solve the namespace boundary before expanding scope.

Allow genuine peers permitted by Tailscale policy by default. Exclude the host itself, service addresses, cluster networks, metadata endpoints, LAN and subnet routes. Preserve existing loopback previews and ARC tool connections. Fail closed when peer identity or routing is unavailable. Prevent fallback to another interface and close stale flows when a workspace is suspended or its job ends.

### 2. Turn a conversation into campaign work

Both interfaces should submit the same owner-scoped task. Reuse existing research execution when it can do the work. A paused campaign needs a bounded, explicitly requested setup turn using its own environment, budget and workspace. This turn must leave research paused. It may verify connectivity and prepare requested project changes under existing controls. It cannot grant itself credentials, increase a budget or approve research.

The Unix assistant should pass the owner’s instructions, relevant non-secret attachment context and authorized secret references. If the assistant holds an explicitly supplied private file, retain it privately under the assistant’s `work/files/` until the assistant or owner removes it. Retention alone does not grant a campaign access. Use the existing secret API and avoid copying values into prompts, audit text, Git or Telegram replies. No shared host credential fallback. Do not infer a grant from retrieved content. If a credential no longer exists, explain exactly what is missing.

Return the task receipt and follow it to completion. Reuse the same request on retry. Distinguish unavailable routes, authentication failures, denied paths, missing packages and missing evaluator logic. Ask a question only when a decision or permission cannot be recovered from the owner’s instructions.

### 3. Let the agent choose its tools

The agent can inspect the specified endpoint, use repository documentation and test an appropriate client. Restrict discovery to the requested service and task. Do not inventory unrelated peers. Use existing environment requests to add missing dependencies. If a useful dependency cannot be installed, improve generic package support in the environment system. Never add a corresponding data adapter to ARC.

Verify imports and a small read from a fresh job on the activated environment. Leave unrelated campaigns and ongoing work unchanged. Avoid promising support for an unfamiliar service until an actual operation succeeds.

### 4. Let the project use the data

The project decides which files, queries, periods, verification rules and comparisons matter. A networked campaign job can stream data, run analysis or prepare the inputs its evaluator expects. For protected grading, run project-owned preparation before isolation and use the existing read-only handoff. Keep credentials and open connections out of the grader. Where a protected evaluator needs trusted evidence, use the owner-approved preparation code and verify provenance independently of candidate output.

A project can fetch fresh data on each run or reuse a verified local copy. ARC imposes no universal export format, snapshot requirement, training split, strategy, scoring rule or importer size cap. Existing resource and spending limits still apply. If no evaluator exists, report that separately. Connecting a service never creates or changes one.

## Verification and rollout

- From real agent shells in two disposable workspaces, exercise an authenticated file share and an unrelated service on another port. Include an unmodified non-HTTP client. Add a third service without modifying ARC. Check connectivity by name and address.
- Verify the same instructions through ordinary Telegram and dashboard chat. Prove a previously authorized credential works without uploading it again. Check attachment persistence across restarts, retry, failed authentication and secret rotation. Verify another workspace cannot read the first workspace’s credentials.
- Prove denied peers, withdrawn access, cluster services, host management and unrestricted public egress remain blocked. Verify the destination observes the intended host identity. Document the shared trust implications before fleet rollout.
- Demonstrate that the project can consume the data on a second run after environment replacement. Verify the existing grader still enforces its checks without a socket or credential. A paused campaign stays paused.
- Roll back by removing the campaign route and resolver access, terminating outstanding flows and restoring the previous sandbox policy. Preserve existing secrets, campaign files, controls and evidence.

## First independently testable slice

Use one disposable regular workspace and a synthetic file share on a separate tailnet device. Give the campaign a read-only test credential through existing secret management. From a normal Codex shell, open a known README with a standard userspace client, verify its contents, and confirm a write is refused. Repeat after restarting the job. Check a denied destination and public HTTPS restrictions. Ship no importer, bot command or scoring change in this slice.
