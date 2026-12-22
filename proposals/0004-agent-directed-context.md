# 0004 — Agent-directed context and persistent working memory

**Status** Proposed · **Date** 2026-12-22 · **Baseline** [ARC at 3b4df41](https://github.com/scrungus/arc/tree/3b4df41ec9672fd3bcbf018f7da6046686d532d8)

**Decision requested** Give the mastermind and workers role-specific MCP tools to inspect ARC and coordinate work during a session. Start with interactive, read-only research retrieval. Move coordination off `.arc-actions.json` as equivalent tools become available.

## Executive summary

Build the smallest possible harness that gives increasingly intelligent models the ability to operate effectively over long periods of time.

An agent should be able to notice a gap in its understanding, search earlier work, inspect evidence and revise its approach before its current turn ends. Give it a short briefing, access to relevant tools and a place to leave notes for its future self. Let the agent decide whether a checklist, a strategy document or no notes at all will help.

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
| Objective, relevant human guidance, approved scope, resource limits, base revision and available tools | Reason for waking, compact changes since the last decision, outstanding commitments and an optional handover | Assigned question, completion conditions, relevant evidence references and any handover for this investigation |

Include counts and continuation handles when a list is truncated. A fresh turn must be able to discover unfinished work without guessing a search term. Keep the controller's record of active work, operator instructions and hard constraints independent of optional notes. Load detailed history, comparison tables and earlier reasoning on demand. Reduce existing automatic context incrementally, after testing retrieval.

## Proposed MCP tools

Names below describe the intended interface. Advertise only tools the current role can use. Check every call again in the trusted handler. Each call returns a result, a precise refusal or a retryable error during the same session.

| Tools | Mastermind | Worker |
| --- | --- | --- |
| `research.search`, `research.get_node`, `research.get_related` | Search and traverse authorised campaign history | Same, including earlier investigations by other workers |
| `research.get_evidence`, `research.get_implementation` | Inspect permitted measurements, provenance and scoped changes | Same within the approved read scope |
| `research.compare_results` | Compare outcomes and identify incompatible baselines, methods or workloads | Same, with citations and missing-data flags |
| `knowledge.search`, `knowledge.read`, `knowledge.propose_update` | Read scoped claims and submit corrections | Same validation path as the mastermind |
| `observations.search`, `observations.inspect` | Inspect permitted events and nearby steps across investigations | Same, including discoveries omitted from reports |
| `investigations.list` | Inspect queued, active, blocked and completed work | See related and competing work to avoid duplication |
| `investigations.create` | Queue an investigation subject to policy | Propose a follow-up linked to the current investigation |
| `investigations.reprioritise` | Change eligible queued work with a revision check | No direct priority changes |
| `notes.list`, `notes.read`, `notes.write` | Manage the campaign director's notebook | Manage the assigned investigation's notebook |

Start with the existing graph. Add knowledge and observation tools when [0002](0002-campaign-knowledge.md) provides the corresponding sources. Keep unavailable tools out of discovery. Retrieve approved evidence projections only. A comparison across incompatible metrics should explain the mismatch rather than rank candidates. No tool can mark a claim verified, modify an approved evaluator, increase an allowance or publish a commit.

## Working memory belongs to the agent

Persist notes across ephemeral sessions using stable campaign and investigation identities. A replacement worker can resume its assigned notebook. Share discoveries through cited observations, findings or knowledge proposals. Keep rough notes separate from independently measured evidence.

An agent may designate a short note for the next invocation. A director might write “Before assigning another indexing experiment, check the unfinished replication in investigation 42.” Supply a bounded excerpt or a reference, show when it was written and allow the agent to replace or clear it. Other notes remain searchable. Never require a handover, strategic schema, phase plan, budget split or periodic reflection ritual.

Notes can become stale or contain misleading instructions. Treat them as attributed text. Current policy, operator decisions and live investigation state take precedence. A notebook backend may later share storage infrastructure with 0002, while keeping separate permissions and trust labels.

## Smallest viable integration

[ARC's existing MCP facade](https://github.com/scrungus/arc/blob/3b4df41/arc_lab/mcp_server.py) serves a synthetic HTTP gateway. Use its tests as a reference. The live mounted runtime needs a separately scoped connection to controller operations. Follow the isolation requirements in [worker executors](../docs/worker-executors.md).

- **Start local.** For the first proof, expose a private stdio MCP server to a single test session over a disposable, authorised snapshot. Reuse the search, pagination and redaction rules in `recall.py`. Keep one implementation of visibility rules for both interfaces. Make no production networking change.
- **Bind live access to the turn.** Before launch, the trusted runtime binds campaign, role, operation, attempt, approval revision, scope and expiry. The caller cannot choose a different identity. Use an authenticated, narrow controller channel for live reads and writes. Stdio alone does not connect a Kubernetes Job to the controller. Review that transport before enabling it. Keep database, vault, Kubernetes and provider credentials outside model-accessible tools.
- **Bound retrieval.** Return small typed results with stable IDs, provenance, confidence, revision and cursors. Search only permitted fields. Enforce per-call and per-turn size, time and call limits. Never return protected grader inputs, raw journals or arbitrary artifacts by digest. Treat results as data. Record tool name, operation, request ID, outcome, cost and referenced IDs without logging private payloads.
- **Make mutations explicit.** Return a stable ID and disposition such as proposed, committed or conflicted. Deduplicate retries by operation and request ID, reject changed payloads under a reused ID and check expected revisions. Recheck authorisation at commit. A committed change survives a later failed turn and retains that attribution. If delivery is uncertain, look up the original outcome before retrying.
- **Keep execution separate.** Creating a queue entry never starts a Job directly. The controller still owns claims and reservations under [0003](0003-concurrent-research.md). A paused campaign refuses new scheduling mutations. Closing or superseding a turn revokes its channel. If tools are unavailable, report the gap without treating it as an empty search or successful write.

## Replacing the coordination file

Roll out by capability on explicitly enabled campaigns. Retain the old protocol for pinned launchers and sealed in-flight operations. Each action has one authoritative input path per turn. Reject duplicate submission through both MCP and a file.

Before retiring the file, inventory [all actions handled by graph capture](https://github.com/scrungus/arc/blob/3b4df41/arc_lab/controller/graph.py#L502-L649). Provide equivalent role-checked operations for recording findings and links, citing artifacts, exhausting a direction, concluding an allowance and making upstream recommendations. Preserve receipt-bound validation where a decision depends on final workspace contents. An immediate acknowledgement can identify a pending proposal without promising it was accepted. Continue collecting prose reports and workspace changes through the launcher.

Drain enabled turns before reverting the protocol. Preserve committed notes, proposals and tool receipts. Never replay model calls or completed writes during rollback.

## Delivery and acceptance

### First PR — prove interactive recall

Use a synthetic campaign containing a decisive finding outside the initial context, a similarly named finding in a second campaign and a protected marker. Extend [recall tests](../tests/test_recall.py), [MCP tests](../tests/test_mcp.py) and [session tests](../tests/test_session.py). Use an offline scripted client first. Record a real pinned-client rehearsal separately before rollout.

- [ ] Exercise the search → related node → evidence sequence as each role. Verify the final decision cites the old finding in the same invocation, without a recall file or second model turn.
- [ ] Prove that direct IDs, search hits, counts, pagination and relationship traversal reveal neither the other campaign nor the protected marker.
- [ ] Test oversized queries, truncated results, channel expiry and an unavailable backend. A failed lookup remains distinguishable from no matches.

### Follow-up gates

- [ ] Resume a fresh director and a replacement worker. Each can recover its own optional handover and discover outstanding work even with an empty notebook.
- [ ] Reject a worker priority change, race two revisions, lose a write acknowledgement and reconcile after restart. Verify one durable effect and no duplicate dispatch.
- [ ] Demonstrate parity for each legacy action before disabling its file path. Confirm that approval, grading and publication checks still hold.
- [ ] Compare current context, current context plus tools, and a smaller briefing plus tools on matched campaigns. Measure missed commitments, duplicate investigations, useful decisions, tokens, retrieval latency and independently confirmed progress. Retain automatic context that demonstrably helps.

## Open decisions

Which live channel preserves mounted isolation with the least operational overhead? How small can the initial briefing be before agents miss important work? Which writes need final receipt settlement? What note retention and sharing defaults should apply after an investigation closes?

This proposal authorises no new network access, live inference spend, campaign changes or deployment.
