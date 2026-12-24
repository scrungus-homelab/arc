# 0004 — Agent-directed context and MCP coordination

**Status** Done · **Recorded** 2026-12-24 · **Proposed** 2026-12-22 · **Baseline** [ARC at 3b4df41](https://github.com/scrungus/arc/tree/3b4df41ec9672fd3bcbf018f7da6046686d532d8)

## Completion record

[ARC 2d18904](https://github.com/scrungus-homelab/arc/commit/2d1890462a5d127d9e0456f2a9818e5edc5d4a80) replaced file coordination with role-specific MCP tools for mounted campaigns. Agents can retrieve evidence during a turn and pass supporting files by reference. The existing graph provides continuity between turns. Proposals [0002](../0002-campaign-knowledge.md) and [0003](../0003-concurrent-research.md) retain their separate knowledge and concurrency work.

[Production rollout](https://github.com/scrungus-homelab/config/commit/2aab77bb43ee8503da534657a1716d1d3da1c431) deployed [ARC 84e47c9](https://github.com/scrungus-homelab/arc/commit/84e47c9f95fc3834e4968fc8d051afee8c56ca63). All 284 automated tests passed. Both roles exercised same-turn retrieval with a scripted provider. The production rollout kept campaigns paused. The original checklist below records the proposed evaluation plan. A live comparison of briefing strategies remains unmeasured.

## Original proposal

**Decision requested** Give the mastermind and workers role-specific MCP tools to inspect ARC and coordinate work during a session. Start with interactive, read-only research retrieval. Replace `.arc-actions.json` with MCP for every campaign in one release.

## Executive summary

Build the smallest possible harness that gives increasingly intelligent models the ability to operate effectively over long periods of time.

An agent should be able to notice a gap in its understanding, search earlier work, inspect evidence and revise its approach before its current turn ends. Give it a short briefing and let it retrieve the details it needs.

ARC owns the durable facts of execution and enforces the limits of each role. It checks permissions, resources, evidence and publication in code. The model chooses the research method. A successful implementation should reduce the effort spent recovering context without hiding information that matters or making the controller prescribe a strategy.

## What changes

Today [the launcher](https://github.com/scrungus/arc/blob/3b4df41/arc_lab/controller/session.py) starts ephemeral Codex turns. [Graph context](https://github.com/scrungus/arc/blob/3b4df41/arc_lab/controller/graph.py#L459-L500) supplies recent records, up to 20 frontier entries, a summary and an index when available. Older history is already searchable. The limitation is the round trip. [Recall](https://github.com/scrungus/arc/blob/3b4df41/arc_lab/controller/recall.py) reads requests from a coordination file and delivers results in a subsequent packet.

For example, a worker sees a regression on unordered input. In one invocation it should be able to:

1. Call `research.search("unordered input")` and find an investigation older than the recent context window.
2. Call `research.get_related(id)` to find the earlier implementation and its evaluation.
3. Inspect the permitted change and compare the two measurements. Discover that the workloads differ.
4. Revise its test, cite the evidence and propose a follow-up before returning its report.

The mastermind can follow the same chain before deciding whether to commission a replication. Neither role should need to finish a turn just to see the result of a query. A human should be able to trace the decision back to the same evidence IDs.

## What an agent sees at startup

| Both roles | Mastermind only | Worker only |
| --- | --- | --- |
| Objective, relevant human guidance, approved scope, resource limits, base revision and available tools | Reason for waking, compact changes since the last decision, outstanding commitments and the latest campaign summary | Assigned question, completion conditions, relevant evidence references and prior work on this investigation |

Include counts and continuation handles when a list is truncated. A fresh turn must be able to discover unfinished work without guessing a search term. Keep the controller's record of active work, operator instructions and hard constraints independent of model-authored summaries. Load detailed history, comparison tables and earlier reasoning on demand. Reduce existing automatic context incrementally, after testing retrieval.

## Where tool definitions and configuration live

Keep the contract in ARC alongside the controller. The paths below are proposed.

| Location | Responsibility |
| --- | --- |
| `arc_lab/controller/mcp/registry.py` | Register each tool's name, description, input and output schemas, permitted roles, limits and handler. Derive discovery and the launcher allowlist from this registry. |
| `arc_lab/controller/mcp/` | Group trusted handlers by domain. Reuse controller operations for graph visibility, queue policy and receipt validation. Keep the transport adapter thin. |
| `arc_lab/controller/session.py` | Generate the required ARC server settings and allowed tool names for each invocation from the trusted turn binding and registry. Pass them through the launcher's existing Codex configuration arguments. |
| Deployment configuration | Supply the trusted transport address and operational limits. Keep credentials out of arguments, prompts and the candidate workspace. |

The launcher already ignores user configuration. Neither a user's Codex profile nor a product's `.arc/` directory should define controller tools or grant privileges. Use the same registry revision for launcher and controller. Fail startup on a missing required server or incompatible contract.

### Product repository boundary

Keep the [project package](../../docs/projects.md) unchanged. At the approved Git revision, `.arc/project.json` identifies the API version, project name and evaluator. `.arc/project.py` supplies the project entry points. Product-specific tasks, prompts, tests and grading logic stay with the package. Keep live campaign settings, tool permissions, credentials and run outputs outside the product tree. A worker patch cannot change the active package or grant tool access.

## Proposed MCP tools

Names below describe the intended interface. Advertise only tools the current role can use. Check every call again in the trusted handler. Each call returns a result, a precise refusal or a retryable error during the same session.

| Tools | Mastermind | Worker |
| --- | --- | --- |
| `research.search`, `research.get_node`, `research.get_related` | Search and traverse authorised campaign history | Same, including earlier investigations by other workers |
| `research.get_evidence`, `research.get_implementation` | Inspect permitted measurements, provenance and scoped changes | Same within the approved read scope |
| `research.compare_results` | Compare outcomes and identify incompatible baselines, methods or workloads | Same, with citations and missing-data flags |
| `artifacts.list(report_id, cursor?)` | Page through authorised output references | Same within read scope |
| `artifacts.read(id, offset, limit)` | Read a capped text excerpt on demand | Same within read scope |
| `artifacts.cite_input(name)` | — | Request a citation to a file in the sealed handoff received by this worker |
| `investigations.list` | Inspect queued, active, blocked and completed work | See related and competing work to avoid duplication |
| `investigations.create` | Queue an investigation subject to policy | Propose a follow-up linked to the current investigation |
| `investigations.reprioritise` | Change eligible queued work with a revision check | No direct priority changes |

Use the existing graph and investigation queue. [0003](../0003-concurrent-research.md#investigation-tools-under-concurrent-scheduling) extends these calls with concurrent claim and revision handling. [0002](../0002-campaign-knowledge.md#knowledge-and-observation-tools-for-mcp) defines `knowledge.*` and `observations.*`. Neither proposal is required for this release.

Retrieve approved evidence projections only. A comparison across incompatible metrics should explain the mismatch rather than rank candidates. No tool can mark a claim verified, modify an approved evaluator, increase an allowance or publish a commit.

## Continuity between turns

Reuse the [existing graph context](../../arc_lab/controller/graph.py). Include only the latest campaign summary, capped at 2,500 characters. Keep unresolved questions, follow-ups and evidence links on their investigations. A replacement worker can retrieve those records by investigation ID. Treat summaries as untrusted guidance. Live state, policy and operator decisions take precedence.

Do not add a notebook, a separate memory index or a required reflection step. Older summaries stay in graph history and never accumulate in the briefing. [0002](../0002-campaign-knowledge.md#working-memory-and-growth-limits) owns reusable claims and their lifecycle.

## Local stdio server per agent turn

Run a local MCP server inside each mastermind and worker runtime. The launcher configures Codex to start it as a child process for the turn. Codex exchanges requests and results over private stdin and stdout. The server forwards scoped calls to the controller API, which authorises each operation and owns durable state. End the server with the turn. No inbound MCP listener is needed in the Job.

`Codex ↔ local MCP server (stdio) ↔ authenticated controller API ↔ campaign state`

### Integration and isolation

[ARC's existing MCP facade](https://github.com/scrungus/arc/blob/3b4df41/arc_lab/mcp_server.py) serves a synthetic HTTP gateway. Use its tests as a reference. The live mounted runtime needs a separately scoped connection to controller operations. Follow the isolation requirements in [worker executors](../../docs/worker-executors.md).

- **Start local.** For the first proof, expose a private stdio MCP server to a single test session over a disposable, authorised snapshot. Reuse the search, pagination and redaction rules in `recall.py`. Extract the visibility rules from the file protocol so they survive its removal. Make no production networking change.
- **Bind live access to the turn.** Before launch, the trusted runtime binds campaign, role, operation, attempt, approval revision, scope and expiry. The caller cannot choose a different identity. Use an authenticated, narrow controller channel for live reads and writes. Stdio alone does not connect a Kubernetes Job to the controller. Review that transport before enabling it. Keep database, vault, Kubernetes and provider credentials outside model-accessible tools.
- **Bound retrieval.** Return small typed results with stable IDs, provenance, confidence, revision and cursors. Search only permitted fields. Enforce per-call and per-turn size, time and call limits. Never return protected grader inputs, raw journals or arbitrary artifacts by digest. Treat results as data. Record tool name, operation, request ID, outcome, cost and referenced IDs without logging private payloads.
- **Make mutations explicit.** Return a stable ID and disposition such as proposed, committed or conflicted. Deduplicate retries by operation and request ID, reject changed payloads under a reused ID and check expected revisions. Recheck authorisation at commit. A committed change survives a later failed turn and retains that attribution. If delivery is uncertain, look up the original outcome before retrying.
- **Keep execution separate.** Creating a queue entry never starts a Job directly. The existing controller still owns dispatch and resource reservations. A paused campaign refuses new scheduling mutations. Closing or superseding a turn revokes its channel. If tools are unavailable, report the gap without treating it as an empty search or successful write.

## Files at turn completion

Keep reports, scoped source changes and supporting files distinct. MCP carries references and coordination requests. The trusted collector handles file bytes after the writer exits.

### Existing mastermind handoff

The mastermind writes supporting files to its private `/handoff` volume. [Dispatch](../../arc_lab/controller/dispatch.py) recovers the collected result for that operation. [Mounted packing](../../arc_lab/controller/mounted.py) combines the attachments with the independently prepared source snapshot in a fresh worker input. The worker reads supporting files under `/input/tree/artifacts` and edits its working copy under `/work`. No writable volume passes between agents. Replace `cite_artifact` with `artifacts.cite_input(name)` and finalise the citation against the sealed input and report.

### Proposed worker output storage

Give each worker a fresh writable `/artifacts-out` outside its checkout. Files placed there are explicit submissions. Start with 64 flat, regular, single-link files and 4 MiB total per attempt. After the writer exits successfully, validate the complete directory and reject unsafe or oversized sets. Transfer files separately from the JSON report. Keep the output claim until durable collection succeeds.

Use the [existing PostgreSQL artifact store](../../arc_lab/controller/storage.py) for these small files. Store each byte sequence once in `arc_artifact` by SHA-256. Add a controller-owned reference per output with an opaque ID, campaign, investigation, report, attempt, filename, byte count, media type and digest. Commit references with the report. Enforce uniqueness by attempt and filename, reconcile identical retries and reject changed bytes. Check access through the owning report on every lookup. A digest grants no access.

Enforce a campaign storage quota in addition to the per-run limit. Account for logical bytes per campaign even when blobs are shared. Surface quota refusal on the report without losing the patch or silently dropping files. Preserve cited outputs with their evidence. Reclaim bytes only when no retained reference remains. Choose the initial campaign quota before release.

### What enters the model context

Add only a file count and report ID to a visible report in the briefing, for example `report 42 · 3 files`. No automatic file listings, excerpts, encoded payloads or per-file graph nodes. Keep file contents out of automatic summaries and search indexes. `research.get_evidence` returns a reference for this material.

Use `artifacts.list` for paginated metadata and `artifacts.read` for explicitly requested text ranges within the turn budget. Return truncation and continuation information. For binary or larger inputs, let the director pass selected output IDs as `artifact_ids` to `investigations.create`. Bind them to the investigation even if another item runs first. Recheck scope, digests, filename collisions and combined handoff limits at dispatch. Materialise only those selected bytes alongside any new mastermind files in the worker's read-only input. No file contents pass through the director's model for this transfer.

Treat worker files as untrusted supporting material. Never automatically feed them to the grader, commit them to Git or count them as independent measurements.

## Replacing the coordination file

Switch every campaign to MCP in one release. Develop and test in synthetic sessions first. Ship no campaign toggle, dual input path or fallback to the file.

Before retiring the file, inventory [all actions handled by graph capture](https://github.com/scrungus/arc/blob/3b4df41/arc_lab/controller/graph.py#L502-L649). Provide equivalent role-checked operations for recording summaries, findings and links, citing artifacts, exhausting a direction, concluding an allowance and making upstream recommendations. Preserve receipt-bound validation where a decision depends on final workspace contents. An immediate acknowledgement can identify a pending proposal without promising it was accepted. Continue collecting prose reports and workspace changes through the launcher.

While the existing campaigns are paused, verify that no turns remain active and reconcile any sealed operations against their original receipts. Back up state, rehearse the migration on copies, preserve outstanding requests and update all launcher pins and campaign templates together. Remove file instructions, collection, parsing and delayed recall delivery. Keep historical receipts readable. Verify each migrated campaign can build a fresh turn before any separately approved resume.

If verification fails, keep campaigns paused and repair the migration. Preserve committed graph records, proposals and tool receipts. Never replay model calls or completed writes.

## Delivery and acceptance

### First PR — prove interactive recall

Use a synthetic campaign containing a decisive finding outside the initial context, a similarly named finding in a second campaign and a protected marker. Extend [recall tests](../../tests/test_recall.py), [MCP tests](../../tests/test_mcp.py) and [session tests](../../tests/test_session.py). Use an offline scripted client first. Record a real pinned-client rehearsal separately before release. This PR is a test milestone only.

- [ ] Exercise the search → related node → evidence sequence as each role. Verify the final decision cites the old finding in the same invocation, without a recall file or second model turn.
- [ ] Prove that direct IDs, search hits, counts, pagination and relationship traversal reveal neither the other campaign nor the protected marker.
- [ ] Test oversized queries, truncated results, channel expiry and an unavailable backend. A failed lookup remains distinguishable from no matches.

### Follow-up gates

- [ ] Resume a fresh director and a replacement worker. With 0002 absent, both can discover outstanding work without a summary. After many summaries, verify only the newest excerpt appears in the briefing and stays within the cap.
- [ ] Reject a worker priority change, race two revisions, lose a write acknowledgement and reconcile after restart. Verify one durable effect and no duplicate dispatch.
- [ ] Submit 64 files with unique markers. Verify only the count and report ID appear in the briefing, page metadata, read a bounded excerpt and attach one binary to a follow-up without exposing bytes to the director. Test quota refusal and recovery after output-volume cleanup.
- [ ] Return a report, patch and worker-generated file in one turn while citing an input of the same name. Verify distinct origins and digests, no artifact in the patch, and no duplicate record on retry. Reject links, excess bytes, missing inputs and cross-campaign reads.
- [ ] Demonstrate parity for every retired action. Verify a stray `.arc-actions.json` has no coordination effect and a missing server stops launch on every migrated campaign. Confirm that approval, grading and publication checks still hold.
- [ ] Compare current context, current context plus tools, and a smaller briefing plus tools on matched campaigns. Measure missed commitments, duplicate investigations, useful decisions, tokens, retrieval latency and independently confirmed progress. Retain automatic context that demonstrably helps.

## Open decisions

How should the local server authenticate to the controller API while preserving mounted isolation? How small can the initial briefing be before agents miss important work? Which writes need final receipt settlement?

This proposal authorises no new network access, live inference spend, campaign changes or deployment.
