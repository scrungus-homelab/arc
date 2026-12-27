# 0020 · When does ARC need another decision?

27 December 2026 · [Proposal](../../0020-model-facing-workflow.md) · [Controller tested](https://github.com/scrungus-homelab/arc/tree/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller)

**Hand off a clear problem immediately. Retrieve evidence that can change the assignment. Bring the Mastermind back when there is a choice.** Testing all three together exposed two issues that shorter prompts alone would miss. A reviewer can commission a repeat and still cause a planning turn before that repeat. A previous briefing can outrank the latest decision on the dashboard.

## Eight controlled cases

[delegation.py](delegation.py) uses the mounted controller, disposable Git and PostgreSQL, scoped MCP handlers and synthetic receipts. It scripts the decisions and the grader. The same decision function sees two provisional findings with identical 1,200-character excerpts. Only their final lines, accessible through scoped reads, distinguish agreement from disagreement. The initial clear case has no findings. The test uses the real reviewer profile, spelled `analist` in ARC.

| Evidence or intervention | What ran through the test boundary | What that establishes |
| --- | --- | --- |
| No reported conflict | Mastermind → worker → grade | An outcome-only implementation request passed admission with one `investigations.create`. No repository diagnosis, tool discovery, separate finding or briefing write was needed to reach acceptance in this fixture. |
| Two matching reports | Mastermind → worker → grade | Two `research.get_node` reads resolved the uncertainty before the same assignment. The matching reports alone never authorised acceptance. |
| Change only the last line of one report | Mastermind → reviewer → Mastermind → replication worker → Mastermind | The planner commissioned review. The reviewer commissioned a controlled repeat. Both reports reached the final planner. No implementation was accepted. |
| Active worker with a permitted blocker | Mastermind → worker → escalation signal | A scoped `research.record_finding` returned `attention=requested`. The scheduler saw that exact event before the worker finished. No patch was accepted. This tests signalling, not immediate dispatch in a full slot. |
| Conflicting reports, review allowance zero | Mastermind only | The controller rejected the commission. The scripted planner recorded the unresolved conflict and queued no substitute. |
| Evidence reference inaccessible | Mastermind only | A real lookup of a nonexistent ID returned an error. The script stopped before assigning. This covers a lookup failure, not a full transport outage. |
| Conflict, prefer the ready replication once | Mastermind → reviewer → replication worker → Mastermind | Both reports still reached the final planner with one fewer intermediate acknowledgement. |
| Same preference plus operator guidance | Mastermind → reviewer → Mastermind → replication worker → Mastermind | The new guidance preempted the preference and was visible to the planner. |

For the first two cases the boundary is acceptance. The blocker case ends at the worker report. For the two unavailable paths it is settlement of the first decision. For review paths it is settlement of the decision after both reports. These boundaries do not establish permanent idleness. The test checks graph outcomes, controller call records, failed requests and ledger charges against the roles that ran. Every synthetic turn carries the same invented usage. **No token saving or improvement in model judgement is measured.** The script supplies the policy, so it cannot show that new wording alone will produce it.

### Why the extra turn happened

The [admission loop](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/control.py#L609-L648) sets `prefer_worker` after a Mastermind launch and clears it when another lane launches. The reviewer consumed that preference. Its finished report was a [wake signal](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/scheduling.py#L160-L244), even though a replication was ready. The intermediate planner in the test made no tool call and simply acknowledged the queue.

In the last two cases the test changes only that cursor preference once, in disposable state, immediately before admission with no active work. It uses the same scheduler and parent checks. This demonstrates the difference in ordering. It is unsafe to set this flag generally. A reviewer could also raise a serious objection, a different line might deserve the slot, or new evidence could invalidate the repeat.

**Next implementation experiment.** At admission, identify the actual reason for the wake. Consider coalescing only the ordinary completion of the reviewer that just commissioned the sole ready repeat for the same approved work. Require a settled commission and current parent, goal, base, approval and budget. If the relationship or urgency is uncertain, keep the planner first. Check *all* unseen signals under the campaign lock, including older ones hidden by the latest report. Never defer operator direction, objections, challenges, cancellation, active escalation, constraints, other competing results or a review that requires judgement. Do not infer urgency from prose. Where ARC cannot establish these conditions from records, leave the current ordering in place.

Preserve the unseen reports until the planner actually consumes them. Recheck at dispatch and wake on failure, invalidation or lost readiness. Compare through the next substantive decision, including delays and rework. Add tests for concurrent signals, restart, a failed repeat, an exhausted allowance and conflicting priorities before changing scheduling. This mechanism does not explain any specific 0018 benchmark turn.

## Administration the controller can remove

| Current model burden | Concrete change to test | What must survive |
| --- | --- | --- |
| Reconstruct the task from several records | Render the authoritative goal and constraints once. Give the worker a short delta for evidence, uncertainty or an intentional method constraint. Keep the original plan and ledger intact. | For ordinary implementation the Mastermind can name the outcome without first discovering the cause. Preserve the protocol for experiments and controlled replications. |
| Ask who is busy, how much is available and whether anything needs review | Attach a bounded, revision-scoped read-only summary. Include this turn's own slot, relevant open work, pending assessment IDs, knowledge review availability, source coverage and a continuation link. | [Knowledge selection](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/knowledge.py#L801-L852) shows at most five selected entries and caps their bytes. Empty selections cannot prove an empty queue. Refresh stale or incomplete facts, and keep all admission checks. |
| Discover a routine tool and reconstruct its arguments | Verify what the provider actually exposes. For already callable actions, remove generic discovery instructions. Supply a verified record reference and revision alongside the fact that needs action. | The [registry](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/mcp/registry.py#L755-L820) includes the ordinary planner actions. Registration does not prove model visibility. Do not add another discovery layer. Keep permission checks and idempotency keys. |
| Look up overlap regardless of context, then re-list the created work | Omit the read only with verified coverage and no material ambiguity. Return the existing ID and distinguish reuse from new work. A collision that could change intent needs a read **before** commitment. | [Earlier replay](README.md) found a repeated ID with a second committed response. A shared target alone does not settle priority, replication or cancellation. |
| File a finding that repeats the report | Capture the ordinary report once via [graph.capture](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/graph.py#L691-L738). Keep a separate finding when another task needs a linkable claim or a timely interruption. | A report does not automatically become a validated premise, a pending claim or an escalation. Keep explicit scoped challenge and review. |
| Rewrite progress for the dashboard | Project the latest activity and decision separately from the last assessment. Use ledger, frontier, grade and receipt records for factual status. Ask for interpretation only when the assessment changes. | Preserve the last assessment and its age, cited evidence, objections, limitations and any assessed IDs. Never mark something reviewed from an ordinary report. |
| Acknowledge a queued action or wait for a dependency | Test the narrow wake change above. Let the controller track routine readiness, waits and changes of state. | Keep the opportunity to intervene before an expensive or contested action and retain unseen signals. |

### Why briefing removal needs a product change

The replay verified that [briefing.attach](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/briefing.py#L89-L143) shows a finished Mastermind decision when no briefing exists. In a rolled-back fixture, an earlier explicit briefing displaced a newer finished decision in the Mastermind field. Simply deleting the briefing instruction can leave that field stale. Show “Latest decision” and “Last assessment” independently, with their times and applicable revisions, before retiring routine status writes.

The same fixture had one evaluation still awaiting assessment after acceptance. [Only an eligible reviewer briefing with explicit reviewed sources](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/briefing.py#L6-L86) creates the assessment edges. That write has a real semantic effect. The synthetic review in the scheduling test concerned provisional reports and did not clear a formal assessment queue.

## How to tell whether the delegation wording works

Use the [proposal's isolated comparison](../../0020-model-facing-workflow.md#isolate-delegation-before-changing-other-variables). In a separately authorised test, pair current main with the same build changing only the Mastermind delegation paragraph. Keep worker prompts, history, evidence, approvals, tooling, seed and grade fixed. Alternate order. Start with a bounded defect, then the matching and conflicting evidence pair above, then a task requiring a specified replication protocol. A reviewer blind to the arm should score whether the planner resolved the right uncertainty, selected an appropriate assignment, unnecessarily solved it first, or missed a disagreement.

Measure planner work before delegation, later duplicated investigation, worker repairs, interrupted work, time to a useful result and verified outcome across roles. Record inconclusive results. Never ask the model to explain every read to make this measurable. Use the [telemetry plan](../../0020-model-facing-workflow.md#telemetry-for-unlabelled-steps) and sampled review. A shorter planner that delegates past a conflict fails this test. So does a planner that moves routine ARC bookkeeping to the worker.

## Reproduction

Use the [first replay setup](README.md#reproduction) with the same pinned controller, local test dependencies and disposable PostgreSQL socket. Run the following in that shell before its exit trap stops the database. The second probe requires the local Codex executable. It uses ARC's loopback test provider and a disposable home with synthetic responses. No subscription or external inference is used.

```sh
python3 "$lab/delegation.py"
python3 "$lab/boundaries.py"
```

All eight controller cases and 39 targeted tests passed on macOS. The loopback probe passed with Codex CLI 0.180.0. The event ordering assertion is intentionally version-sensitive. Recheck it after a runtime change. The controller and event probes are independent. No experiment modifies the deployed scheduler or provider.
