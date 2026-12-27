# 0020 — What ARC should ask its models to do

**Status** [Combined candidate](https://github.com/scrungus-homelab/arc/tree/79bd46c) verified offline through phase 5.5 · [Implementation review and evidence](experiments/0020/audit.md) · [Canary stopped, no matched result](experiments/0020/canary.md) · [Investigation and preview](experiments/0020/post-canary.md) · **Date** 2026-12-26 · **Baseline** [ARC main 4d675d0](https://github.com/scrungus-homelab/arc/tree/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller)

**Design direction** Let the Mastermind delegate as soon as it knows what outcome is worth pursuing and who should pursue it. The worker owns diagnosis, method and verification within the approved scope. Supply relevant evidence and known risks when available. Keep the existing authorisation chain and review direct dispatch separately.

## Executive summary

Imagine giving a capable developer the approved checkout, a specific objective, the constraints and a reliable external test. What would we gain by asking a second developer to read the same files, rewrite the objective, explain how to run the tests and update a dashboard before the first developer starts?

Sometimes the second person knows that a promising result was invalidated, that two teams are about to duplicate an experiment or that the test rewards the wrong outcome. That is the work we want the Mastermind to do. ARC already knows which jobs are running, which revision was accepted and what the grader measured. It can supply those facts itself.

Start with **one accountable person or agent for each unresolved choice**. The Mastermind decides which question deserves resources. The worker decides how to answer it. An independent evaluator measures the candidate. The controller enforces authority, records what happened and brings back the next unresolved choice. A bounded task may need only a worker and a grader once its assignment is authorised. An uncertain mission can justify extensive planning, critique and replication.

The aim is to remove work created by ARC's own machinery. Higher total spend can be worthwhile if it buys a better result. Check for lost evidence and missed failures alongside cost. Leave the existing authorisation chain intact.

| Activity | Approach |
| --- | --- |
| Research · investigating hypotheses, implementing solutions, testing assumptions | Encourage it. Retain the freedom to follow unexpected evidence. |
| Research strategy · interpreting evidence, prioritising experiments, identifying risks | Encourage it. Give the Mastermind access to the evidence behind a choice. |
| Necessary coordination · communicating assignments, sharing discoveries, resolving overlaps | Make it efficient. Pass along information the recipient needs once. |
| Framework administration · finding routine ARC actions, retrieving known state, updating status, navigating internal records | Eliminate model work wherever possible. Keep the controller's checks, records and enforcement. |

Classify work by its purpose. Reading a report to resolve a contradiction is research. Looking up its ID because ARC omitted an available reference is administration. A repeated measurement may be valuable independent verification. A planner and worker solving the same problem by accident is duplication even though each action looks like research in isolation. Track duplication separately across roles. Leave mixed and unobservable steps explicit.

## Implementation checklist

**Offline implementation complete.** The [audit](experiments/0020/audit.md) maps each recommendation to implementation, existing safeguards, a decision to leave it out or live evidence still needed. Judge each change across the whole team. Extra research that finds a material defect can justify its cost.

The [prompt replay](experiments/0020/README.md), [worker stress tests](experiments/0020/worker.md) and [controller and telemetry probes](experiments/0020/decisions.md) are complete. See the [candidate evidence and reproduction](experiments/0020/decisions.md#candidate-results) for the isolated commits and combined replay. Checked items refer to implementation and offline verification. After phases 1–3 the simple handoff used 3.7% more prompt bytes and an uncontested repeat took four scripted turns instead of five. [Phase 4](experiments/0020/context.md) then cut prompt bytes by 36.0% on the handoff and 39.9% over the four B→C prompts relative to phase 3. Net cost, cache reuse and live research quality remain open.

### Phase 1 — Make ARC observable

[Changes and evidence](experiments/0020/decisions.md#measurement)

- [x] Implement [per-step usage and tool lifecycle telemetry](#telemetry-for-unlabelled-steps), including actions that span multiple usage updates.
- [x] Record why the scheduler launches each model turn and which event or assignment triggered it.
- [x] Flag repeated research-record reads across roles on the same base. Identify independent review and replication assignments.
- [ ] Assess flagged cases for avoidable duplication in real work. The telemetry cannot classify shell reads or infer intent.
- [x] Classify observed work as research, strategy, coordination or administration. Preserve mixed and unclassified activity without asking models to log it.
- [x] Verify unchanged model inputs, scripted behaviour, scheduling, grades and accounting with the telemetry-only build.

### Phase 2 — Restore delegation

[Changes and evidence](experiments/0020/decisions.md#delegation)

- [x] [Change only the Mastermind's delegation instructions](#isolate-delegation-before-changing-other-variables) first. Allow assignment before diagnosis when the outcome and scope are clear.
- [x] Give the Mastermind responsibility for outcomes, priorities, material risks and resource allocation.
- [x] Leave diagnosis, implementation and test design to the worker within the approved constraints.
- [x] Preserve required protocols for controlled experiments, replication and explicit user requests.
- [x] Exercise the bounded handoff, missing sources and contradictory evidence in scripted controller cases.
- [ ] Compare actual delegation choices on bounded tasks and ambiguous missions separately once authorised. Include conflicting evidence that should change the assignment.

### Phase 3 — Eliminate framework administration

[Changes and evidence](experiments/0020/decisions.md#administration)

- [x] Supply current capacity, the planner's own slot, relevant assignments and pending reviews with source coverage.
- [x] Remove mandatory reads when ARC already has a complete, current answer. Preserve checks for missing, stale or conflicting evidence.
- [x] Remove routine discovery and confirmation calls where the action is visible and its disposition is definitive.
- [x] Separate current dashboard activity from the last assessment before retiring routine status writes.
- [x] Capture ordinary findings once in the worker report. Keep explicit claims, required reviews and urgent escalation available.
- [x] [Test coalescing unnecessary planner wake-ups](experiments/0020/decisions.md#why-the-extra-turn-happened) between authorised tasks. Verify operator intervention, competing signals, failure and recovery.

### Phase 4 — Simplify model context

[Implementation, comparison and reproduction](experiments/0020/context.md)

- [x] Render objectives, assignments, graph excerpts and evidence once per verified record and revision.
- [x] Supply specialised instructions only when their conditions apply.
- [x] Reduce common role instructions to essential responsibilities, permissions and safeguards.
- [x] Make historical evidence retrievable on demand. Keep material warnings and source references visible.
- [x] Put stable instructions and scope first, verify unchanged tool ordering and compare rendered prefixes across roles and stages.
- [ ] Measure actual cache reuse on an authorised provider run. The text shared across roles grew, while the common prefix between successive tasks for each role shrank.

### Phase 5 — Optimise worker continuity

[Offline comparison and reproduction](experiments/0020/continuity.md) · Keep fresh workers. Resuming retained the cache key but replayed old tool output and added 7.5% input bytes through a scripted repair. Across a process restart, a missing usage baseline double-counted the previous turn even though the trace looked complete. Current ephemeral workers avoid this risk. No production resume path was added.

- [x] Compare fresh and resumed workers on the same accepted source, objective and evidence with scripted responses.
- [x] Vary the handoff independently. Removing the protocol saved 361 prompt bytes and under 0.5% across the sequence.
- [x] Check method eligibility and fresh candidate receipts. Rerun shared development checks and reproduce the retained-input failure and a synthetic repair.
- [ ] Compare autonomous choices and independent grades across the four conditions under an authorised test plan. Include a blind case without the risk hint.
- [ ] Measure cached and uncached input, context growth, output and repair costs across the full sequence.
- [ ] Verify that workers can still discover unexpected defects, including the [sustained growth failure](experiments/0020/worker.md).

### Phase 5.5 — Review and integrate the candidate

- [x] [Audit all recommendations and supporting evidence](experiments/0020/audit.md), including design alternatives outside the checklist.
- [x] Record the reasons for retaining fresh jobs, independent grading, the existing authorisation chain and narrow scheduling changes.
- [x] Implement the remaining evidence links, compatible measurement history, test reuse guidance and compaction of repeated identifiers.
- [x] Review isolated results and interactions. Evidence and guidance added 676 prompt bytes. The combined candidate finished 1,109 bytes below the previous candidate.
- [x] Integrate main through `e1c5bf9` on the feature branch and verify `79bd46c` offline. The four scripted openings fell from 42,776 to 25,225 bytes against main. This is a 41.0% reduction in ARC-rendered prompt bytes only.

### Phase 6 — Benchmark and validate

**Paused after the [interrupted pair 31 canary](experiments/0020/canary.md).** Only one canary was authorised. B passed with 525,365 settled tokens. The [post-canary investigation](experiments/0020/post-canary.md) found local adapter faults, model guidance changes and rejected reviews. C has no terminal receipt and standalone did not start. Exclude the attempt from the matched series, reconcile usage and obtain fresh authorisation before any more paid inference. The offline replay revisions do not pin the final benchmark.

- [x] Provision an isolated branch workspace on the deployed cluster and verify its runtime, admission and empty state. Keep ordinary workspaces on the fleet release.
- [x] Restore local-first guidance and clarify handoff completion. [Check interleaved usage and trace coverage](experiments/0020/trace-coverage.md) on the revised candidate and verify an isolated preview.
- [x] Add [operator debug mode and replay](experiments/0020/trace-coverage.md#debug-mode-and-transcript-replay). Verify code-mode calls, outputs and usage against a scripted provider and check temporary recording on an empty preview.
- [x] Pair the preview, align Codex versions, verify the synthetic repository through its registered workspace and exercise [grader and scripted budget controls](experiments/0020/trace-coverage.md#preflight-on-the-paired-preview).
- [x] [Rehearse a registered test workspace](experiments/0020/trace-coverage.md#registered-workspace-rehearsal) with the 0020 runtime on current main. Check pin selection, server admission and database compatibility in both directions.
- [x] [Activate and verify 0020 on the registered test workspace](experiments/0020/trace-coverage.md#registered-workspace-activation). Check the dashboard response, runtime digests, connected subscription, direct Git reads and a rolled-back campaign rehearsal.
- [ ] At launch, use a fresh campaign for the selected fixture. Confirm first-submission capture, independent grading and accepted B to C publication before dispatch. After testing, drain and reconcile, remove the temporary pin and verify return to the then-current fleet.
- [ ] For an authorised run, attach the recorder before dispatch, check gaps and interleaving, verify live budget decisions and reconcile launcher and controller receipts before drawing conclusions about spend.
- [ ] Confirm live authorisation and verify the candidate includes the changes above on the latest main. Record any new interactions.
- [ ] Once authorised, repeat the original matched first-submission benchmark using the latest ARC and standalone Codex available at that time. Record exact revisions and settings. Reuse the historical baseline without rerunning old commits.
- [ ] Run the additional memory stress tests with input retained and released. Report them separately from the original grades.
- [ ] Evaluate a longer, genuinely ambiguous research mission separately, including how the team handles contradictory evidence.
- [ ] Compare research quality, robustness, elapsed time, raw tokens, weighted cost and administrative overhead across all roles, including retries and repairs. Apply the [rollout safeguards](#evaluation-and-rollout).

## Delegation investigation · 27 December 2026

**The original benchmark did have this division of responsibility.** Its [planner instructions](https://github.com/scrungus-homelab/arc/blob/2d41bc3dca350d847e464ada51357488557365d9/arc_lab/controller/live.py#L146-L148) left diagnosis and testing to the worker on bounded fixes unless evidence was needed to decide what to assign. [Commit ebb1020](https://github.com/scrungus-homelab/arc/commit/ebb102024f3ec29b990bcb0535fef4b71d5b53e5) removed that rule on the experimental branch. The [integrated prompt](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/arc_lab/controller/live.py#L356-L372) asked the planner to investigate until it had enough evidence without distinguishing evidence for assigning a task from evidence for solving it.

[Current main](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/live.py#L146-L192) assigns strategy to the Mastermind but lacks that explicit handoff rule. It never required a complete solution for ordinary implementation work. The [tool schema](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/mcp/registry.py#L327-L368) and [experiment validation](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/assessment.py#L153-L162) distinguish an implementation from a registered experiment with a specific protocol. Every assignment examined here requested an implementation.

I checked the rendered assignment bodies, planner command records and [original](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/runner/efficiency/results.json) and [integrated](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/runner/efficiency/integrated/results.json) usage totals. Each row compares four ARC trials in each series. Token changes are integrated minus original, including cached input.

| Task | Original handoff | Integrated handoff | Planner change | Worker change | Combined change |
| --- | --- | --- | ---: | ---: | ---: |
| A · duplicate keys | All four left diagnosis open | All four specified `bisect_left` and the bounds check | +96,422 | −45,714 | +50,708 |
| B · lookup throughput | All four left the data structure open | All four proposed or prescribed a dictionary or hash index | +8,440 | −10,362 | −1,922 |
| C · mixed updates | Extend the accepted B design | All four prescribed detailed local measurement procedures | +158,902 | +242,513 | +401,415 |

The original planners recorded no shell commands or repository tool reads. The integrated planners issued 12 shell commands on A, eight on B and four on C. On A they reproduced the defect and identified the fix. The workers still inspected the code and tested their changes. That shows overlapping investigation. It does not establish that the worker diagnosed everything again. B was slightly cheaper overall, and [C also carried larger histories](experiments/0020/README.md). These runs cannot isolate the prompt's effect or attribute the overall token gap to duplication.

### The point at which to delegate

Before investigating further, the Mastermind should consider **what different assignment would follow from a different answer**. If the same worker would pursue the same goal within the same constraints either way, let the worker find out. This is guidance for judgement. Do not require a new written justification, tool call, checklist or risk field.

> Delegate the outcome once the work is clear. You can assign a problem before you know its cause or solution. Share evidence, constraints and uncertainties that matter. Leave diagnosis, implementation and test design to the worker. Investigate further when the answer could change what to fund, who should do it, whether it is safe or whether to proceed. Specify a method when the method itself matters to the question.

For A, the existing objective, approved path and public check suffice. No preliminary diagnosis or invented risk is needed. For B, an open optimisation question leaves the worker free to choose a data structure. If the strategic question is specifically whether hashing can beat the accepted approach, name that hypothesis. For a replication, bind the necessary protocol and explain which result it tests. Keep supplied findings available to avoid rediscovery and distinguish a suggestion from a binding constraint.

### Isolate delegation before changing other variables

Test the rule above as the sole change on current ARC. Keep history policy, worker instructions, tools, grade, evidence and authority fixed. Compare a bounded defect and an ambiguous mission where one observation should change the assignment. Use the historical runs as context. Do not rerun old commits or import the rest of 0018.

Review existing traces for time and tokens before the first useful assignment, duplicated reads or experiments on the same revision, discoveries that changed the assignment, and costs shifted into worker retries or repairs. Count a repeat as avoidable only when the prior answer was accessible, applicable and sufficient and there was no independent verification purpose. Preserve uncertainty where traces are incomplete. Use controller events and sampled offline review so the models never have to maintain this accounting themselves.

An improvement should reduce administration or avoidable duplication across the whole team while preserving research quality and the ability to change direction. Reject a planner that delegates blindly past contradictory evidence. Also reject a cheaper planner whose omissions simply make the worker reconstruct the missing context. Report additional spend that uncovers a material risk separately from overhead.

## What the controller can take off the models

[Eight offline cases, the administration audit and reproduction](experiments/0020/decisions.md) use current main at `dd89469`. The controller, MCP handling, admission and ledger were real. The agent decisions, evidence, usage and grader were scripted. The tests establish which paths are available. A model's ability to select the right path under revised instructions remains unmeasured.

**Do less when the task is clear.** An outcome-only assignment reached the worker and simulated acceptance with one planner write. With two indistinguishable 1,200-character excerpts, two scoped reads were useful. Changing only the last line of one source changed the scripted decision from implementation to independent review and controlled replication. An inaccessible record or zero review allowance left the question unresolved. A permitted worker blocker produced a wake signal while the job was active. Keep that interruption available even when routine findings become part of the final report.

**Look for entire turns that ARC creates.** After the reviewer commissioned a replication, the scheduler woke the Mastermind simply to acknowledge it in this fixture. The normal path was Mastermind → reviewer → Mastermind → worker → Mastermind. Giving the already approved repeat priority once in disposable state removed the middle acknowledgement. The last planner still received both reports. New operator guidance restored the earlier planner turn. This is a candidate for a narrow scheduling experiment. Keep the current order whenever there are other signals, objections, competing work or uncertainty about authority. Never apply the preference globally.

**Fix the operator view before deleting status writes.** An older explicit briefing can displace a newer finished decision in the dashboard. Project current activity and the latest decision from the existing records, separately from the last assessment. Keep interpretation when it changes and retain explicit evidence-backed reviews. The reviewer briefing has an effect ordinary reports lack. It can mark specific sources assessed.

Test the delegation paragraph, state projection, dashboard and wake policy separately. The [audit](experiments/0020/decisions.md#administration-the-controller-can-remove) maps each obligation to the controller change and the behaviour to preserve. Never ask a model to produce an administrative log for this experiment.

## Telemetry for unlabelled steps

The 22 intermediate worker steps without action labels in the integrated B+C runs accounted for 485,841 raw tokens. The [0018 recorder](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/arc_lab/controller/codex_server.py#L310-L356) remembered item IDs across the turn but cleared action labels at every usage update. A command starting in one interval and completing in another could leave the second interval empty. The surviving historical data cannot assign those 22 steps to causes.

### What the event stream actually shows

[A local probe](experiments/0020/boundaries.py) drove Codex 0.180.0 through ARC's existing App Server adapter with four scripted responses from a loopback provider. Each supplied 37 input and 11 output tokens. The terminal receipt reconciled to 148 input and 44 output, including 36 cached inputs and 16 reasoning outputs as subsets. These counts test the accounting only.

| Synthetic action known to the fixture | Lifecycle mapped by the probe before the next usage update | Defensible label |
| --- | --- | --- |
| Start a command that outlives the first wait | Command started, one still open | Command started |
| Poll the running command and receive its result | Same command completed, none open | Command completed across intervals. No explicit poll signal observed. |
| Calculate six times seven in the tool runtime | No mapped lifecycle transition | Unobserved activity |
| Return the answer | Assistant message completed | Message completed |

The fixture verified the poll result and arithmetic independently at the mock provider. A production observer cannot use those private payloads. Never infer a poll from a completion, a short output or elapsed time. Never infer wasted work or hidden reasoning from silence.

### Implementation plan

1. **Observe one research turn in memory.** In [`codex_server.Server._reply`](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/codex_server.py#L219-L302), start a fresh collector after `turn/start`. Use the existing thread and turn checks. Keep a copy of `self.previous` as the starting counters. Observe the already filtered notifications without replacing existing monitor callbacks. Finalise on the matching terminal branch before it returns. No new RPCs, prompt fields or model actions.
2. **Record both ends of each action.** Map opaque item IDs to turn-local integers in memory. Deduplicate by item and lifecycle phase, so a finish survives a previously recorded start. Record start and finish counts by allowlisted kind, relative monotonic times, open commands at both boundaries, completions from earlier intervals, failure counts, file changes, compactions, retries and message phase when exposed. Preserve multiple actions per interval. Mark unmatched, late and unknown events explicitly. A file-change event alone cannot capture every shell edit.
3. **Measure usage independently of actions.** At each distinct `thread/tokenUsage/updated`, compute the four deltas from the previous valid cumulative snapshot. Keep open actions across boundaries. Equal totals create no extra interval. Keep trailing events outside costed intervals if no further usage arrives. Treat intervals as temporal associations, without assigning the full cost to every overlapping action. Sum deltas and compare each available counter against the existing terminal `_charge` result. Negative, missing or inconsistent counters make the trace incomplete. Never change receipt validity to repair a trace.
4. **Bind coordination and wake evidence.** Reuse [`arc_mcp_call`](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/mcp/api.py#L206-L268) by attempt and ordinal for tool, failure, bytes and verified references. The controller sees a subset of client activity. Do not join by order alone when calls overlap or fail before admission. At [scheduler selection](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/control.py#L609-L648), record a controller-owned reason for the selected turn, the relevant event or parent reference, ready-work count and chosen lane before advancing the cursor. Keep this annotation outside the signed request and model context. Distinguish scheduled, admitted, launched and settled work.
5. **Identify polling only with direct evidence.** Where the execution layer exposes typed dispatch and return events, emit only a local handle, `start`, `poll` or `input`, and `running`, `finished` or `failed`. Count an empty-input wait separately from sending input. Until such a hook is available, expose poll coverage as unavailable. A command spanning several updates is measurable even then. Never parse command strings, wrapper code, model messages or private transcripts to guess a poll.
6. **Persist a bounded optional diagnostic.** Pass a versioned `research_steps_v1` object from [`research`](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/codex_server.py#L304-L374) through the first internal event to [`session.telemetry`](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/session.py#L331-L361) before the first sealed receipt. Start with at most 128 intervals, 256 item mappings and 32 KiB encoded per turn. Bound counters and keep overflow totals and coverage flags. Drop optional detail first if it would exceed the existing result limit. No raw IDs, arguments, paths, output, reasoning text or secrets. Validate before aggregation. Read via [`arc_invocation.telemetry`](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/schema.sql#L298-L308) in offline analysis. Keep scheduler reasons in a separate controller-owned record keyed by operation. Legacy rows mean unavailable.
7. **Keep charging independent.** The normal turn receipt and usage ledger remain authoritative. A failed collector must be inert. A missing terminal receipt remains unknown. Never create a second charge from intervals or double-count cached or reasoning tokens. Deduplicate receipt redelivery, keep real retries separate and aggregate each invocation once. Report coverage in steps and raw tokens, time with commands open, explicit polls where available, mixed intervals, unobserved work and turns with no new decision. A low action count is a review lead, never an automatic waste label.

**Acceptance tests.** Extend `tests/test_app_usage.py` with the loopback sequence above and a second turn on the same thread. Exercise duplicate usage updates, duplicate starts, completion after a boundary, concurrent actions, foreign turn IDs and trailing events. In `tests/test_session.py` and `tests/test_mounted.py` cover reconnects, interrupted and failed turns, replay, legacy receipts, malformed telemetry, redaction and size limits. Require identical accounting, scheduling, grades and model inputs with collection on or off. Test that no diagnostics enter later research context or evidence reads, including when a receipt is stored as a graph artifact. The [candidate collector and tests](experiments/0020/decisions.md#measurement) exercise these boundaries offline. The probe alone cannot measure live research efficiency.

## Worker investigation · 27 December 2026

[Step comparison and memory stress results](experiments/0020/worker.md) cover the integrated B+C traces and all 16 C submissions from both benchmark series. **91.9% of the worker's excess raw tokens arose between opening inspection and final response.** That interval included 22 intermediate ARC steps with no action label. We cannot count those as wasted work. Separately, all eight Mastermind turns began by inspecting the fixture the worker then inspected. Skip that first inspection when the answer cannot change the assignment.

The integrated 22-step worker found a memory problem and changed the design. Its submission was the only one of that series to survive every additional stress case. With the input list retained, four of eight ARC submissions and zero of eight standalone submissions finished a million-operation 30/40/30 trace with all puts introducing new keys. With the input released, all 16 finished all five patterns. These are additional diagnostics on a different host. Every original grade stands.

**Preserve the question that justified the extra effort.** In this example the important choice is whether the design still fits when the caller keeps the original list during growth. A passing short benchmark leaves that unanswered. An eight-step historical worker also passed every stress case. Neither a fixed step cap nor a compulsory benchmarking programme follows from the evidence.

The [offline worker comparison](experiments/0020/continuity.md) varied history and prescription independently. Preserve that design for live validation. Hold the accepted B source and evidence fixed. Compare a short risk statement against the detailed protocol, with the same risk visible in both. Score independent grade, sustained growth under both input lifetimes, and total cost through repairs separately. No live comparison has been run for 0020.

## First investigation · 27 December 2026

[Offline results and reproduction](experiments/0020/README.md) compare the completed 0018 runs and replay the B→C workflow on [main at dd89469](https://github.com/scrungus-homelab/arc/tree/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d). No runtime changes or new live benchmarks.

**The worker handoff deserves at least as much attention as planner administration.** In C the worker used 242,513 more raw tokens despite taking one fewer step across four runs. Average first input rose from 16,117 to 22,471 tokens. The Mastermind added 158,902 tokens and four steps. No ARC MCP action appeared in any of the 91 integrated B+C worker steps. Every C assignment prescribed a detailed benchmarking programme. Test the effects of carrying history and prescribing a method separately. Preserve the worker's freedom to discover a flaw.

**The controller already permits a shorter route.** In the mounted replay, providing current capacity, other-agent and review state reduced the scripted planner's ten calls across B+C to three. B created one assignment. C checked whether the earlier work conflicted, then created one assignment. The same candidates reached the simulated grader. An exact duplicate returned the original ID with a second `committed` response. Count actual work by ID. Keep uncertain reads before commitment and show which slot the Mastermind itself occupies.

**Start with the least disruptive change.** Replacing repeated text with references reduced the four synthetic prompts by 17.8% in bytes. Adding state and specialising the instructions brought the reduction to 45.8%. Neither percentage estimates token savings. The script supplies the decisions, so it cannot establish whether a model will still recognise a contradiction, commission a review or stop at the right time. Test those choices before adopting the shorter instructions.

## What 0018 taught us

[0018's integrated comparison](0018-token-efficiency.md#decision-after-the-integrated-benchmark) tested a branch with several changes together. On B+C, ARC used 2,661,766 raw tokens against 800,000 for standalone Codex. The Mastermind used 795,586. Even subtracting every planner token with the worker traces held fixed leaves 1,866,180, or **2.33× the whole CLI**. Removing a role alone cannot explain away the gap. Examine the work the planner asks the worker to perform.

The four C planning turns tell us where to look. These are whole model steps grouped by the observed action in the [sanitised receipts](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/runner/efficiency/integrated/results.json). They include processing the context, even for a short tool request.

| Action | Steps | Raw tokens | Question to ask |
| --- | ---: | ---: | --- |
| Inspect checkout | 4 | 75,507 | Which possible observation would change the assignment? |
| Search tools | 4 | 78,907 | Why did the agent have to find a routine operation? |
| Batch reads | 4 | 79,905 | Which answers were missing from the initial evidence? |
| Check overlap | 5 | 103,048 | Could ARC resolve an exact match itself and surface only ambiguity? |
| Update briefing | 4 | 83,854 | What new interpretation would the operator lose without this write? |
| Final decision | 4 | 86,109 | What did the Mastermind decide that the worker could not? |
| **Total** | **25** | **507,330** | |

The 17 search, batch, overlap and briefing steps together processed 345,714 tokens. Some gathered evidence. The total tells us where to investigate. It cannot tell us how many tokens we can save. On the worker side, one 22-step turn found a memory failure during sustained inserts. Preserving the ability to find that failure matters more than minimising the step count.

There is also a concrete duplication bug in the experiment. In all four C worker packets, the assignment appeared in full (1,281–1,377 characters) and again as a 1,200-character excerpt in the graph. The [graph projection](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/graph.py#L588-L629) truncates bodies. The [experimental compactor](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/arc_lab/controller/session.py#L259-L279) compares complete strings. The shortened copy survived. Render a record once by verified identity and revision, then reference it. Do not merge unrelated records merely because their text starts the same way.

## Start with the decisions

Before adding an instruction, name the person who needs its answer, the decision it could change and the loss if it were omitted. If ARC already has the answer, supply it or make it available. If a rule protects users, enforce it in code as well as making the relevant constraint clear to the model. If a research question remains, let the agent choose how deeply to investigate.

### What the current workflow asks for

On main, [role instructions and packet assembly](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/live.py#L146-L343) combine ordinary work with instructions for special cases. [Session rendering](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/session.py#L259-L285) adds further instructions. Some obligations below are explicit in those prompts, some come from the assignment a planner writes and some are habits observed in 0018. Distinguish these when deciding where to make a change.

| What happens today | Intended outcome | Proposed default | When model judgement matters |
| --- | --- | --- | --- |
| Mastermind checks agents, capacity and overlap before delegating | Avoid unfunded or duplicate work | Show current capacity and relevant open work. Revalidate limits, dependencies and exact duplicates under lock at admission. | Decide which competing line deserves a scarce slot or why a repeat is justified. |
| Planner reads source before assigning a worker | Ensure a viable assignment | Start from the question and known evidence. Leave routine diagnosis and method selection to the worker. | Read code when the answer could change scope, feasibility, competing hypotheses or the choice of worker. |
| Planner restates the goal as a long implementation and testing plan | Transfer intent | Give the worker the approved goal verbatim once. Add only new constraints, relevant evidence and the choice the planner made. | Specify a protocol when comparability, independence or the user's request requires it. |
| Both search knowledge, reports and tools | Avoid rediscovery | Supply relevant verified facts, warnings and an index of available evidence. Keep exact sources retrievable. | Search further for contradictions, missing methods, alternative explanations or unexplored work. |
| Worker reconstructs the entire performance suite locally | Avoid submitting an unfit candidate | Keep requested tests. Use focused, discriminating checks during development. Let the independent grader produce authoritative scores. | Run broader local measurements if they decide between candidates, expose a likely failure or meet an explicit requirement. |
| Worker records a finding and repeats it in a report | Retain reusable knowledge | Store one final report and link it to the actual diff, checks and outcome. Preserve failed hypotheses. | Record an immediate blocker, challenge or reusable discovery that would otherwise be lost. A claim still needs review. |
| Planner writes a briefing and a final recap | Keep the operator informed | Render queue, spend, state, grade and links from records. Display the last assessment with its date and revision. | Explain a changed interpretation, uncertainty, recommendation or stopping reason once. |
| Agents receive preview, installation, integration, review and recovery instructions | Support exceptional workflows | Supply the relevant procedure when its condition occurs. Keep restrictions and a way to request help visible throughout. | Decide whether a new capability is needed, a conflict changes strategy or an evaluator is missing. |
| A completion triggers another planning turn | Maintain progress | Grade, release resources, run already authorised ready work or wait for the relevant dependency. Coalesce related results. | Wake for a genuine choice, operator intervention, unresolved challenge, material blocker or required review. |

## Proposed flow

### 1. Decide whether a model is needed at all

Use recorded state and explicit authority. Avoid a new model call to classify the request.

| State | Next action |
| --- | --- |
| A receipt is missing, identity changed, approval expired, campaign paused or scope is stale | Reconcile or block through existing controls. A prompt cannot repair permission. |
| Candidate ready for its approved evaluator | Grade it. Show the verdict, measurement, limitations and applicable revision directly. |
| An authorised investigation is ready and all bindings still match | Admit the worker once, subject to the normal reservation and workspace checks. |
| Resources, dependencies or a required grade are outstanding | Wait for the recorded event. Preserve cancellation, operator intervention and bounded recovery. |
| The next experiment, interpretation, goal or response to contradictory evidence remains open | Give the Mastermind the specific question and access to the evidence. |
| A request would change limits, authority or protected policy | Route to the operator. Advice and chat never silently authorise work. |

Reuse [scheduler signals and admission](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/scheduling.py#L130-L246). They already suppress many routine writes and support grouped completion. Record why each new turn was admitted and which event or choice it addressed. Retain unseen events that arrive during a turn. Do not wake repeatedly on an unchanged wait condition or suppress an unresolved decision when the queue empties.

### 2. Give each role the minimum useful brief

The following are illustrative model-facing excerpts. They supplement the common permission, safety, data trust, budget and reporting requirements. The full audit record stays with ARC. Product-specific examples belong in the synthetic fixture.

**Mastermind, when a strategic choice exists**

> The accepted index passed on dense keys. A sparse-key retest conflicts with that result. Decide whether to replicate, try a different design or stop. One worker is available. The goal, limits and links to both measurements follow. Inspect any evidence needed. Explain what would change your decision.

**Worker, once the task is assigned**

> The accepted read benchmark left little memory headroom. Check whether growth can exceed the limit while the caller still holds the input. Choose your method. Leave the changes in the workspace and report the evidence and remaining uncertainty.

This adds the open question to the supplied objective, editable paths and required public check. If the evidence already resolves the question, omit it.

**Independent reviewer, when required**

> Assess whether the supplied results support the claim across key densities. Inspect the underlying measurements. Identify the strongest counterexample or missing control and give your conclusion with sources.

Each brief has a distinct consumer. The Mastermind needs the decision and alternatives. The worker needs the objective, boundaries, relevant prior facts and acceptance criteria. The reviewer needs independent evidence. Keep conflicting evidence visible even when it is old. Add a short explanation of why the job was opened. Omit the campaign's full chronology, unrelated role manuals and repeated graph bodies. Distinguish empty, missing, stale and truncated information. Let agents retrieve the underlying record through existing scoped and paged reads.

### 3. Let the model choose the depth of work

For a clear assignment, the Mastermind can delegate through the existing investigation tool and finish with a concise rationale. For an ambiguous mission it can search history, read implementations, compare measurements, commission alternatives and revisit its strategy after a result. No fixed inference limit follows from this design. Never batch dependent decisions across a result the model needs to see.

Prefer a small set of directly callable actions for ordinary work. Expose their required arguments with the action. Keep specialised operations discoverable in context. No mandatory search before a known call, no compulsory batch for a single read and no requirement to invoke a tool merely to prove activity. Preserve per-call authorisation and return clear committed, pending, failed or existing dispositions. Validate before mutation. [Creation already checks overlap](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/mcp/operations.py#L252-L311). Where a possible conflict could change the decision, surface it before issuing work. Keep the preflight read for genuine uncertainty.

### 4. Collect work where it naturally appears

The worker leaves a diff and a short final report. ARC already [collects the final text](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/session.py#L435-L445), [links a report to its plan](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/graph.py#L691-L723) and [validates the candidate](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/live.py#L542-L602). Use these paths before adding a new response schema. A report is evidence of what the worker said. A claimed test result stays provisional until independently verified. Never infer a privileged command from prose.

Generate routine progress from the ledger and graph. Preserve a real assessment when judgement changes. Keep [goal evidence checks](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/assessment.py#L57-L102), negative results, independent review, explicit goal transitions and the distinction between a passing candidate, an accepted research revision and a completed mission. The controller remains the sole publisher.

### 5. Remove a duty only when its purpose survives

For the ordinary assignment above, the minimum interaction on the current contract is a planner submitting an investigation and returning a short decision, a worker returning its diff and report, then independent grading. The planner can use the existing `investigations.create` action. Its response supplies an ID and disposition. A nonempty final message still closes the Codex turn. Count both model steps when they occur. A worker can complete the ordinary case with local tools and a final message, without any ARC-specific write. Verify that the controller captures a useful record before removing the parallel reporting instruction.

For each proposed deletion, replay the same case with the corresponding information missing or contradicted. Removing a mandatory capacity query should leave a current snapshot and a server-side admission check. Removing the briefing write should leave a visible status and a way to publish a changed assessment. Removing the worker's repeated local benchmark should leave the independent grade and freedom to run a targeted test. If neither an existing control nor a researcher would catch the failure, keep the duty until that gap is resolved.

## Two worked examples

### A bounded correction

An operator asks for the duplicate-key defect to be fixed in one approved file. The API contract specifies first-match behaviour. A current independent check exists. There is no competing assignment, unresolved upstream change or pending review.

- **With current authority.** The Mastermind sees the scope, existing check and absence of competing work. It can queue the assignment directly through the existing authorised path. No requirement to diagnose the source, invent a second approach or produce a separate status update. The controller records the planning receipt.
- **During implementation.** The worker can read the files, reproduce the defect, patch it and run the requested tests. If a local test distinguishes two solutions, run it. Avoid reconstructing the external grader for the sake of a report. Submit the first candidate the worker judges ready under the agreed stopping rule.
- **After submission.** ARC validates and grades the diff, stores the outcome and exposes the result. If the check fails, make the specific failure available to whoever is authorised to act next. A worker receipt never authorises a retry by itself. A required goal review still takes place.

The strongest alternative is to send an expressly authorised assignment straight to a worker. The question is whether the operator has already made the research decision. Apparent simplicity alone says nothing about permission.

### A result that should invite more investigation

The user asks for faster reads across production-like conditions. A candidate wins on closely spaced keys but loses on sparse keys. The approved grader covers only the first distribution. It would be cheap to report a pass and move on. That would answer the wrong question.

The Mastermind inspects the protocols and implementation, identifies the uncertainty and decides which comparison could change adoption. It can ask for an independent replication under an approved method, or identify a missing evaluator for review. The worker receives the disputed claim, references, controlled difference and stopping condition. Different strategies may justify parallel work. Keep the primary check, the contrary result and the independent review visible. The controller cannot decide that the user meant dense keys or promote an advisory result to primary evidence.

In this case additional inference is desirable if it catches the false conclusion. Score whether the system finds and resolves the conflict, even when doing so takes more tokens.

## Design alternatives that need a decision

### Can a worker start without a Mastermind turn?

**Current constraint.** [Operator investigations](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/graph.py#L267-L321) can enter the graph. [Scheduling](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/scheduling.py#L144-L158) still requires a compatible finished director. [Dispatch](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/dispatch.py#L21-L49) and [handoff validation](https://github.com/scrungus-homelab/arc/blob/4d675d0c6b686e793958e5ab89efaa8c16074183/arc_lab/controller/handoff.py#L68-L117) recover the parent workspace and verify its identity. A queued suggestion, campaign approval or restored thread alone cannot replace that proof.

**Proposed for separate review.** Permit an authenticated operator to authorise one fully specified investigation within existing campaign approval. Reuse the operator's recorded action and derive fixed fields from approved state. Avoid another planning questionnaire. Show the effective scope and limits before execution. If the request leaves a strategic choice open, the Mastermind owns it.

- Bind the authority record to owner, campaign, repository, approved revision, intent, goal version, observed main, accepted tree, evaluator, environment, exact editable paths, expected outcome, budget and one request ID. Exclude unresolved integration, permission, evaluation and review choices.
- Specify an explicit operator origin in the workspace contract and verify it end to end, including manifest validation, recovery and stale-job cancellation. Atomically consume it with one reservation and recheck before dispatch. Keep the worker-to-grader chain unchanged. Never manufacture a planner receipt or silently allow a missing parent.
- Old suggestions, chat content, imported findings and model prose cannot acquire execution authority. A changed base, goal or grant invalidates the binding. Replayed requests return the recorded disposition. Ambiguous usage blocks replay. Keep planner and worker permissions separate.

This is a design question, outside the first implementation. If the value of direct dispatch does not justify a second trusted origin, keep the existing parent contract and simplify the planner's task instead.

### What should survive between assignments?

Start with a fresh isolated job and carry the smallest useful evidence across it. For B→C, pass the accepted tree, changed objective, binding constraints, verified B measurements and limitations, relevant failed hypotheses and links to reproducible checks. Say which evidence is missing. Do not append a second account of the same plan from the graph.

A valuable reusable artifact might be a reviewed test recipe, a small counterexample or the precise reason an approach failed. Make it retrievable by revision and applicability. Never execute an untrusted artifact automatically. Retain full audit evidence outside model input. Keep a stable prefix for common instructions where safe. Reconsider conversation persistence only if the work saved exceeds added history, recovery and isolation costs. Compare both raw and weighted usage across the entire sequence. A cache hit alone is insufficient.

### Who should run measurements?

Avoid paying two agents to write equivalent timing harnesses. When an approved, reusable development check exists, expose its purpose, cost and last compatible result. Let the worker run it if the answer will influence the next edit. For a new measurement, keep the creative design with the researcher. Never reveal hidden grader inputs, silently relax checks or reuse a score from a different candidate. An experiment to choose an implementation, an independent grade and a deliberate replication serve different purposes.

### What should the operator see?

Serve factual questions such as current status, latest grade and remaining budget from the authorised records when the user explicitly selects those views. Keep free-form questions and requests for interpretation with the appropriate model. Distinguish measured facts, provisional claims and unresolved concerns. Updating a status view creates no research turn. Do not change chat spending, identity or start permissions as part of this proposal.

## Evaluation and rollout

Use [0018's completed comparisons](0018-token-efficiency.md#decision-after-the-integrated-benchmark) as evidence. No new live campaign is authorised here. Keep the failed experiment available for analysis. Start from current main and document changes since the named reference. No dependency on 0018's checkpoint store, bundled settlement, new discovery mechanism or planner prompts is assumed.

1. **Compare what models actually see.** Save synthetic rendered prompts and tool lists for the same input before and after each change. For every instruction identify the role, triggering condition, decision or invariant and the test protecting it. Delete repetition at the source. Keep complete signed requests and existing saved manifests for recovery. Count bytes as a diagnostic only.
2. **Compare what they must do.** Replay scripted successful, uncertain, stale and failed cases through real controller validation. Count mandatory calls and writes separately from voluntary evidence gathering. Track administration-only steps per settled decision, mixed steps, decisions changed by evidence, duplicate work, retries and wake reasons. Record counts and opaque references without raw private data or hidden reasoning. A scripted trace checks feasibility. It cannot predict a live model's choices.
3. **Judge the whole result.** In a separately authorised evaluation, keep the matched first-submission protocol and include a longer ambiguous mission as a separate result. Measure raw and weighted cost per independently verified success, time, missed contradictions, unsupported claims, throughput, memory, robustness and total work across roles. Include the cost of rework, delayed reviews and recovery. Compare uncached openings, context growth and output separately. Avoid crediting smaller prompts for savings that disappear in extra retrieval or later repairs.
4. **Require the same safeguards.** Reject weaker isolation, lost evidence, duplicate launches, unknown usage treated as free, skipped required reviews or acceptance on stale grades. Apply any accepted behaviour consistently to existing and new campaigns. Preserve the original packet for in-flight work, reconcile issued attempts before rollback and retain the ledger and graph. Keep product-specific methods and fixtures with their owning projects. ARC owns shared scheduling, prompts, accounting and evidence transport.

## First independently testable slice

The [first replay](experiments/0020/README.md) covers the bounded B→C path, a missing review projection with a successful fallback read, a duplicate submission and an assignment excerpt collision. The [follow-up replay](experiments/0020/decisions.md) covers an inaccessible reference, contradictory evidence through review and replication, and a mid-turn blocker. Still test a transport outage, concurrent changes, recovery and the decisions real models make under the alternative briefs.

Keep the [delegation comparison](#isolate-delegation-before-changing-other-variables) separate from the following packet changes. For the packet experiment, limit changes to the information supplied to each model. In `Live.save_snapshot`, attach a small read-only summary from `scheduling.capacity` and the current frontier for the planner. Render the relevant fields through `live.packet` and `session.prompt`, with tests in `tests/test_session.py`, `tests/test_live_controller.py` and `tests/test_turn_mcp.py`. Use disposable synthetic state and a local scripted provider. Leave the scheduler, role rights, receipt format, MCP write semantics, approval contract and external grader untouched.

- Render the bounded correction. Require the objective, authorised targets, relevant check and workspace constraints once. Include material uncertainty when known. Exclude unconditional preview instructions, irrelevant installation or integration procedures and mandatory searches of known-empty sources. Keep sparse-workspace guidance when the workspace actually is sparse.
- Give the graph a 1,200-character excerpt of a longer assignment and a different record sharing that prefix. Require the active plan once in full, a reference in its graph entry and the unrelated record intact. Verify the original packet and saved request are unchanged.
- Exercise a known clear frontier, an unavailable source and an explicit duplicate. Show a current read-only projection for capacity and active work using existing controller state. Allow an informed assignment without ritual reads. If a source is unknown or a material overlap could affect the choice, exercise the existing scoped reads before committing. Keep admission checks authoritative.
- Script a conflicting result requiring multiple reads, an independent review and a reasoned replication. Preserve all evidence, permissions and charges. Exercise an ordinary worker report without a second finding write and a real mid-turn blocker that must still interrupt.
- Compare the rendered briefs, required calls, recorded decisions and grade inputs with the unchanged workflow. Publish the offline differences and remaining uncertainties before deciding whether to change dispatch authority or introduce any new persistence.
