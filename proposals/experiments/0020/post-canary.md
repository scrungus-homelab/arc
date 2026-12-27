# Pair 31 investigation · 27 December 2026

[Proposal 0020](../../0020-model-facing-workflow.md) · [Stopped canary and accounting](canary.md) · [Candidate](https://github.com/scrungus-homelab/arc/tree/79bd46c)

**B passed. The cost increase was real for this attempt. Its cause cannot be isolated to the workflow changes.** Against the four-pair integrated mean, B used 295,944 extra raw tokens. The Mastermind accounted for 76.4% of the difference. Uncached input fell by 4,652 while cached input grew by 298,927. The extra 1,669 output tokens account for the balance. The higher cache hit rate coexisted with a 34% increase in weighted spend. We never ran the matched standalone arm or completed C.

## We removed useful guidance as well as duplicates

The [controlled prompt comparison](context.md) measures four ARC openings on the same scripted path. Verified references alone took 43,819 bytes to 35,173. A [second change](https://github.com/scrungus-homelab/arc/commit/255ec92) shortened or conditionally selected instructions and warnings, removing another 8,839 bytes. The [combined comparison](audit.md) used a different starting build and measured 42,776 → 25,225 bytes. These are rendered bytes. For the live B planner and worker the opening input counts were only 894 and 570 tokens below their integrated means.

- [The projection](https://github.com/scrungus-homelab/arc/blob/79bd46c/arc_lab/controller/model_context.py) collapses verified repeats and represents some history by reference. The original packet and enforcement remain. A recoverable reference still costs a read when the omitted detail matters.
- [Main](https://github.com/scrungus-homelab/arc/blob/e1c5bf9/arc_lab/controller/session.py) explicitly told the worker to use local tools. [The candidate](https://github.com/scrungus-homelab/arc/blob/79bd46c/arc_lab/controller/session.py) still points to the approved snapshot. It drops that instruction. [Common coordination guidance](https://github.com/scrungus-homelab/arc/blob/79bd46c/arc_lab/controller/live.py) now names repository reads for pinned evidence before describing the role. That can encourage retrieval of files already present. We cannot tell whether that prompted these particular calls.
- The older planner guidance tied review to resolution and described more of the backlog, stopping and missing-evaluator cases. The shorter version says to use review for goal decisions and await only outstanding work. The unchanged [tool description](https://github.com/scrungus-homelab/arc/blob/79bd46c/arc_lab/controller/mcp/registry.py) says to review once per turn. A model reading that could infer an obligation. The controller enforces a maximum. Assignment alone requires no goal decision.
- The role edit also dropped explicit reminders that changes are optional and follow-ups should be useful. Some specialist guidance is now conditional. Preserve explicit non-implementation outcomes and the remedies for missing checks when relevant. Scripted submissions test feasibility and cannot measure how an autonomous model interprets the instructions.

## Follow the handoff

[Offline receipt audit](canary_audit.py) compares cumulative usage, terminal receipts, recorded item boundaries and the local MCP callback log. Supply the private pair directory as its only argument. No login, provider request or database is involved.

| Planner | Steps | Successful create recorded at step | Later steps including final reply | Later raw | Of which cached |
|---|---:|---:|---:|---:|---:|
| B retry | 19 | 13 | 6 | 94,592 | 91,141 |
| C | 11 | 8 | 3 | 58,165 | 56,656 |

The later steps total **152,757** raw tokens, including 147,797 cached. The intermediate steps before the two final replies total 116,161. These intervals include mixed activity and necessary output. They are not a savings forecast. A tool boundary does not identify the full cost of that call.

1. B's first planner used four steps and 44,615 tokens reporting an unavailable tool host. The second turn overlapped the repair. Its adapter saw 11 calls including capacity, two overlap checks and research about the earlier blocker. The planner was counted in its own one-slot allocation. The human-readable capacity message could therefore report all slots occupied even when a new assignment could be queued. The earlier failure provided a legitimate reason to investigate recovery.
2. After B's successful create, the primary trace shows a failed review, discovery, then a review that returned successfully. Only the latter review appears in the controller callback log. C first recorded a failed create without a matching callback, then list and discovery, a successful create, another list and review. The stored evidence cannot identify the exact validation errors. A successful tool response for a pending write does not establish settlement.
3. Both workers received a graph diagnostic titled `Review rejected`. The private replay state no longer contains the original arguments and rejection bodies. The following experiment identifies a reproducible mechanism. It cannot establish which disposition either live planner supplied.
4. B had no earlier assignment history in its planning snapshot. C inherited the implementation, its grade and shared target. A check for related work in C is useful. Capacity and current assignments were already supplied. Re-read them when stale, conflicting or incomplete. A list can be useful when a request failed or its outcome is uncertain.
5. The planner handoffs still repeated scratch, preview and trust guidance in assignment bodies of 989 and 1,092 characters. C's planner executed a shell command. These observations alone cannot establish that the Mastermind solved the task twice.

### Settlement experiment

Run [handoff_probe.py](handoff_probe.py) against `79bd46c` using the [disposable replay setup](README.md). This script adds observation calls outside the original call counter. Its purpose is to test state transitions. Do not use it for call or cost comparisons.

All three scripted B→C runs had the same candidate files and two acceptances. Capacity agreed with the planning packet, overlap returned zero and two matches respectively, and in each case the immediate list contained the committed assignment queued without an owner.

| Action after creating the only queued assignment | Immediate review response | After the planning receipt |
|---|---|---|
| End turn | No review requested | Both assignments progressed without diagnostics |
| Retain and await_result | Pending successful receipt | Both rejected with `missing outstanding result` |
| Retain and continue | Pending successful receipt | Both accepted and produced extra goal records |

[Goal settlement](https://github.com/scrungus-homelab/arc/blob/79bd46c/arc_lab/controller/agenda.py#L306-L318) checks for a different outstanding operation. A queue entry by itself fails that test. Ending the planning turn lets scheduling proceed. Keep reviews for actual decisions, required assessments, completion and user direction.

## Failures in the local harness

- The local installation initially copied the CLI without its companion executable. A successful startup did not exercise a command. Removing the first receipt arithmetically would still leave 480,750 raw tokens on B and would leave recovery history in the second turn.
- Full reads and reads outside the editable subset reached a GitHub transport missing from the local fixture. Seven B worker reads and one C worker read failed. One B worker read, the C planner read and one C worker read succeeded. The corrected fixture passed 24 offline read checks. B also ran real implementation tests. We cannot classify all additional worker activity as overhead.
- The adapter performed a global scratch path substitution across rendered text. It rewrote an already-expanded planner path in both worker assignments, producing an invalid nested path. Restore the native workspace layout. Never substitute across untrusted assignment or evidence text. No saved evidence proves the workers used that path.
- The observer consumed usage before the App Server adapter filtered by thread and turn. All settled primary totals reconcile. B's second invocation has seven other usage updates peaking at 80,659 and seven controller callbacks absent from that primary trace. The counts alone cannot connect the two. Multi-agent switches were disabled. The flat meter discarded identifiers. Keep the unknown amount reserved separately. The C worker reported 165,848 before interruption with no receipt. Its final command showed a diff and exit status 1, insufficient to infer a failed test. The budget guard stopped the run. No evidence supports treating C as a failed candidate or counting a further allowance.

## What to change and test next

- Tell the worker to start from the supplied files for ordinary edits and tests. Use remote reads for missing files, history, other revisions or independent provenance. Keep material constraints and grade links in context. Test a complete snapshot and one with a genuinely missing dependency.
- Clarify that queueing is allowed while the planner holds the current slot. State that a committed assignment can end the turn. Describe review as at most once when a goal decision is needed. Keep additional assignments, useful investigation, escalation, necessary checks and independent verification available. Do not impose a call limit. Test genuine concurrent work, stale evidence and conflicting results beside the simple handoff.
- Record opaque run, operation, thread, turn and call references before aggregating. Reconcile the provider stream with tool transport, controller disposition and receipt settlement. Record bounded error categories and whether a read changed the decision, where observable. Keep unclassified events separate. Never retain raw tool arguments, private content, tokens used for authentication or hidden reasoning.
- Use the [deployed preview workflow](https://github.com/scrungus-homelab/arc/blob/76b09d0d2050b2cf361bbcd3953d70ec7fec2d4a/docs/previews.md) for the next authorised test. A branch preview of `79bd46c` on deployed `e1c5bf9` passed image and helper checks, a synthetic shell and receipt fixture, controller readiness, dashboard authentication checks and scheduler dry runs for all three job shapes. It has separate state and two configured slots. The shipped CLI was 0.173.0, the local canary used 0.180.0. Confirm the actual version for each arm at run time. A fresh preview requires its own test access and a proven synthetic repository path before live use. No new benchmark ran.

The initial preview preserved the canary's model-facing behaviour. The [follow-up](trace-coverage.md) records the subsequent prompt changes, observed time and token breakdown, and remaining transcript gaps.
