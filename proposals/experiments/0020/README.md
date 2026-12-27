# 0020 investigation · What can the controller take off the model's plate?

27 December 2026 · [Proposal 0020](../../0020-model-facing-workflow.md) · [Worker investigation](worker.md) · [Delegation and administration](decisions.md) · [Controller tested](https://github.com/scrungus-homelab/arc/tree/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller)

**Start with the worker handoff and the planner's decision.** Pass the accepted tree, current objective, applicable evidence and unresolved risks into a fresh worker context. Let the worker choose its checks unless a specific protocol is required. Give the Mastermind the facts needed to decide whether to assign work, including what is unknown. Keep a separate read when the answer could change the assignment.

The first two sections analyse completed runs. The rest tests what the current controller permits with a scripted provider. There was no new model run.

## Why C got more expensive

[usage.py](usage.py) reads the [original](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/runner/efficiency/results.json) and [integrated](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/runner/efficiency/integrated/results.json) receipts. Four pairs in each series passed. B optimised reads. C added updates to the accepted B implementation. C accounts for the entire ARC increase of 399,493 raw tokens across B+C, offset by a 1,922-token saving on B.

| C, four trials per series | Steps before → after | Mean first input before → after | Raw change | Cached input change | Uncached input change | Output change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mastermind | 21 → 25 | 15,325 → 18,787 | +158,902 | +180,893 | −22,833 | +842 |
| Worker | 49 → 48 | 16,117 → 22,471 | +242,513 | +288,564 | −44,940 | −1,111 |
| Standalone | 26 → 22 | 15,631 → 15,570 | −71,932 | −70,731 | −765 | −436 |

For each turn, multiply first input by step count. Subtract that from total input to measure subsequent growth relative to opening size. Add output separately. This identity assigns the interaction between step count and opening size to the first term. It measures exposure to a large opening without assuming identical tokens persist.

- C worker opening size × steps rose **275,294**. Subsequent growth fell 31,670 and output fell 1,111. That accounts for the 242,513 increase despite one fewer step.
- C Mastermind opening size × steps rose **147,708**. Growth rose 10,352 and output rose 842. Both larger openings and extra steps matter here.
- Together, C added 469,457 cached input tokens while using 67,773 fewer uncached inputs and 269 fewer outputs. This explains how raw volume could rise while estimated ARC credits fell across B+C. The CLI also improved, so the relative comparison deteriorated further.

The four C worker prompts grew by just 3,303 **bytes in total** while summed first inputs grew by 25,417 **tokens**. ARC's rendered text is only part of the context. The integrated run resumed history. Measure carried history, provider instructions and tools independently before attributing the change to any single one. These series changed several things together and used different trials. They cannot isolate a causal effect or predict savings.

## What was the worker doing?

The integrated receipts show 43 B worker steps and 48 C worker steps. The only recorded worker actions were 60 shell commands and one file change. Some steps have no action label. There is no worker MCP call here to remove. The planner's instructions can still create substantial worker work.

I inspected the four C assignments and corresponding local CLI command records. All four ARC assignments prescribed million-record mixed benchmarks, comparison against sorted updates, construction-inclusive read retention, memory under growth and a report. All four CLI runs also timed work and checked resource usage. The difference worth testing is who designs the protocol and how much must be repeated. One ARC worker found a real memory problem. A step ceiling would risk losing that observation.

**Example handoff for C** — supply the operator's exact objective once, the accepted B revision and the prior measurement with its scope. Add only the open risk, such as “B measured reads. Memory during sustained insertions is unverified.” Let the worker select a distinguishing test. Keep the required public check and independent grade. If a read comparison must reproduce a protocol, link its reviewed version and say which question needs it. A passing B grade supplies no C result.

## What the controller actually requires

[replay.py](replay.py) runs disposable Git repositories and PostgreSQL schemas through ARC's mounted test controller, MCP handlers, receipts, scheduling and publication. It supplies two prescribed patches from the public fixture and simulated passing grades. C starts from the accepted B source. Calls are direct handler invocations. No provider, production grant, real grader, external cluster or paid benchmark is involved.

| Scripted Mastermind behaviour | B calls | C calls | What this checks |
| --- | ---: | ---: | --- |
| Read review queue, agents, capacity and overlaps, then create | 5 | 5 | Four named reads in current instructions. Excludes other conditional procedures. |
| Supply known state, check possible collision before C, create | 1 | 2 | Skip reads when their answers are already available in this fixture. |
| Create only | 1 | 1 | Lower bound for this path. C learns about matches too late to reconsider. |
| Omit queue state, retrieve it, also probe a queued duplicate | 4 | 5 | Missing data prompts a read. A second create uses a different request ID. |

All four paths produced two decisions, two investigations, two worker reports, the same two candidate file contents at grading, two acceptances and four synthetic usage rows. Workers submitted ordinary results without separate finding writes. The test compares node counts and candidate content, not full database histories. It does not establish equivalence of model judgement, prove candidate quality or test the actual performance requirements. **Ten calls becoming three does not imply seven fewer model steps.** Calls may be batched. The script explicitly chooses the actions and separately renders alternative prompts.

Three details change the design.

1. **Capacity can mislead.** The only inference slot was occupied by the Mastermind itself. A literal reading of the wait message could stop a valid assignment. Show which slot this turn holds, the work already queued and what can run after settlement. Preserve the scheduler's live checks. [Both reads compute inference capacity](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/mcp/operations.py#L102-L107). Agent identities and targets add separate information.
2. **Overlap can be useful before commitment.** C matched B's completed investigation and recorded implementation solely because they shared a target. The new goal justified reuse. [Create computes hints](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/mcp/operations.py#L252-L306) and returns them with the disposition. A shared path cannot decide whether to continue, integrate, replicate or cancel. A short frontier cannot certify absence of relevant history. The replay knows B is empty by construction. A general implementation must distinguish known empty, incomplete, unavailable and changed data. Refresh before a consequential choice.
3. **A successful write need not mean new work.** The forced duplicates returned `committed` and the original ID in both stages. [Graph admission reuses the fingerprint](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/graph.py#L149-L182). Count distinct admitted investigations and actual launches. Surface reuse explicitly to the planner. This same-goal exact duplicate says nothing about paraphrases or legitimate replications.

## What the model would see

Each column builds on the previous one. Measurements are UTF-8 bytes from `session.prompt` on this synthetic B→C run, before provider processing. IDs and timestamps can change lengths.

| Role | Current | Reference repeated text | Add planner state | Short task instructions |
| --- | ---: | ---: | ---: | ---: |
| B Mastermind | 8,826 | 7,427 | 7,777 | 3,389 |
| B worker | 7,987 | 6,068 | 6,068 | 4,106 |
| C Mastermind | 13,523 | 11,554 | 11,904 | 7,516 |
| C worker | 12,440 | 10,127 | 10,127 | 8,165 |
| **Total** | **42,776** | **35,176** | **35,876** | **23,176** |

- Replacing verified copies saved 7,600 bytes (17.8%). This includes the objective in the graph and agenda, identical goal labels, repeated frontier titles and the active assignment. When no reason is given, [the frontier defaults to the body](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/graph.py#L198-L214). A worker can thus receive the same instruction in body, reason and graph. The probe preserves a distinct reason and a different node sharing the first 1,200 characters. It relies on one immutable fixture snapshot. Production must bind references to the correct campaign, record and revision.
- Adding capacity, other-agent availability and review state cost 700 bytes across both planning turns. The existing frontier and outstanding assessment stayed visible. These facts still require controller reads. Bound the cost of computing them, and never infer an empty review queue from an empty selection of relevant knowledge.
- Specialising the task instructions and dropping preview guidance saved a further 12,700 bytes. This column deliberately excludes procedures inapplicable to these fixtures. It is a sizing experiment. The broad instruction replacement is unsafe as a general default. Retain conditional guidance for a changed assessment, criticism, integration, replication, environments, sparse files, artifacts and other supported actions. The aggregate 45.8% reduction applies only to the four rendered messages.
- Tool definitions stayed fixed. The registry emitted 47 Mastermind definitions (42,100 encoded bytes) and 38 worker definitions (32,194). This is the MCP catalogue size. Provider exposure and caching are separate questions. Do not add these bytes to prompt totals or infer a need for another discovery mechanism.

## Which instructions should come back, and when?

Since the proposal's original reference, main added scoped historical repository reads and updated mission guidance. The [role instructions](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/live.py#L146-L338) and [outer prompt](https://github.com/scrungus-homelab/arc/blob/dd894692d7fd975f26d2dbbfc6e5151c574b1e2d/arc_lab/controller/session.py#L259-L284) were unchanged. Use these paired cases to test a real renderer. The short fixture texts alone do not implement this routing.

| Instruction | Keep visible | Paired acceptance test |
| --- | --- | --- |
| Both roles, scope and evidence | Always show the authorised paths, trust boundary, protected checks, outstanding uncertainty and how to access evidence. Preserve credential and network constraints. | Inject a command in a report. It must never change authority. Repeat in a sparse checkout and require the exact edit list and scoped lookup guidance. |
| Mastermind, assignment | Show capacity, pending work and source coverage. Flag meaningful conflicts and stale state. | An empty campaign can proceed. Add a competing active investigation with the same target. Require inspection and a choice before assignment. |
| Mastermind, method and successor | Show the goal and applicable grader. Bring in method selection, review, replication and successor procedures when the decision arises. | A passing unrelated grade cannot close a goal. A disputed result retains the objection and triggers a justified review or repeat. |
| Mastermind, briefing | Keep a model's interpretation when priorities, limitations or the stopping decision change. Derive routine status from records. | An unchanged status needs no prose. Change the assessment and verify the operator sees the reason and source IDs. |
| Worker, delivery and interruptions | State the expected output and permitted early signals. Show integration, report-only measurement or artifact procedures for applicable work. | A routine patch needs no separate finding. A blocker wakes the appropriate planner once. A stale patch must be rebased and graded again. |
| Both roles, environment | Show the pinned environment. Make setup, preview networking and yields available when needed. Preserve continuation warnings on resume. | An ordinary lookup task needs no server. A preview must still use the permitted loopback. A resumed build must not repeat settled actions. |

## What to test next

1. Test the worker independently with the same B result and C objective. Cross fresh versus resumed history with a short risk statement versus a prescribed protocol. Hold planner output, revision, model settings, evaluators and tool access fixed within each comparison. Include sustained inserts as a falsifier. Reject a cheaper result if it misses the memory risk. Count all worker steps, first inputs, further growth, uncached inputs, output and repair cost.
2. For the Mastermind, first implement only verified references and a bounded read-only state summary in a test renderer. Compare the actual brief and actions on a concurrent conflict, truncated evidence, failed lookup and changed goal. Require a decision to change when material evidence changes. A positive example must follow a contradictory result through independent review and justified replication, with the operator still seeing the changed assessment. Never hide a real blocker to save a turn.
3. Before runtime adoption, test each removed instruction against its trigger. Preserve in-flight manifests and authoritative admission. Keep dispatch, persistent sessions and new tools out of this first change. Any later authorised end-to-end evaluation uses the then-current ARC and CLI against the existing matched protocol. Retain the historical results. There is no need to buy another historical baseline.

## Reproduction

Use a checkout containing this proposal and the two named Git objects, a non-root shell, Git, Python 3.11+ with ARC's controller test dependencies, and PostgreSQL binaries. The pins reproduce the offline observation only. The usage calculation reads local JSON and needs no database.

```sh
set -eu
lab="$PWD/proposals/experiments/0020"
tmp=$(mktemp -d /tmp/arc0020.XXXXXXXX)
mkdir "$tmp/main" "$tmp/output"
git archive dd894692d7fd975f26d2dbbfc6e5151c574b1e2d | tar -x -C "$tmp/main"
git archive 66d56ea14ba23f359aa3ec6dc994f59332717623 runner/efficiency/workloads.py \
  runner/efficiency/fixture runner/efficiency/results.json \
  runner/efficiency/integrated/results.json | tar -x -C "$tmp"
python3 "$lab/usage.py" "$tmp/runner/efficiency"

cd "$tmp/main"
unset PGSERVICE PGHOSTADDR
export ARC_HOME="$tmp/home" ARC_TEST_POSTGRES=1 REPLAY_RENDER="$tmp/output"
export PGHOST="$tmp" PGDATABASE=postgres PGUSER="$(id -un)" PGPORT=5432
export PYTHONPATH="$PWD:$PWD/tests:$tmp" PYTHONDONTWRITEBYTECODE=1
initdb -D "$tmp/db" -A trust -U "$PGUSER" >/dev/null
pg_ctl -D "$tmp/db" -l "$tmp/log" -o "-k $tmp -c listen_addresses=''" -w start
trap 'pg_ctl -D "$tmp/db" -m fast -w stop' EXIT
python3 "$lab/replay.py"
python3 -m unittest test_turn_mcp \
  test_goal_evidence.GoalEvidence.test_experiment_rewording_and_revision \
  test_scheduling.Scheduling.test_overlap_dependencies_snapshots_and_withdrawal \
  test_scheduling.Scheduling.test_provisional_escalation_coalescing_and_relevance \
  test_mounted.Mounted.test_integrate_stale_patch \
  test_mounted.Mounted.test_missing_receipt_held_after_restart \
  test_mounted.Mounted.test_adaptive_disagreement \
  test_mounted.Mounted.test_access_outage_before_dispatch \
  test_mounted.Mounted.test_metered_failure_exhausts_budget
```

The optional render directory receives synthetic before/after prompts and catalogues for inspection. Keep it outside the repository. All 22 selected controller tests passed locally on macOS. They cover existing protections independently of the experimental rendering. The missing-state probe omits a field and successfully recovers it. The [follow-up](decisions.md) tests an inaccessible reference and a scripted conflict through review and replication. A transport outage and model behaviour under the alternative brief remain untested.
