# 0001 — Adaptive evaluators with a protected research objective

**Status** Done · **Recorded** 2026-12-24 · **Proposed** 2026-12-22 · **Revised** 2026-12-24 · **Code reviewed** [84e47c9](https://github.com/scrungus-homelab/arc/tree/84e47c9) (original baseline `591157c3e93c`)

## Completion record

[ARC fc92b45](https://github.com/scrungus-homelab/arc/commit/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef) shipped opt-in CPU lookup experiments, independent analist reviews and controller-enforced votes from both the analist and mastermind. Tier 2 remains advisory. With nomination enabled, the mastermind selects candidates for the human-approved primary evaluator. Acceptance still requires a passing primary grade.

The [production rollout](https://github.com/scrungus-homelab/config/commit/f01862d3309020afdb239badcd19a81f60269935) passed readiness and health checks. All 307 Linux tests passed, including the disposable PostgreSQL and mounted evaluator rehearsal. All three campaigns remained paused.

The design and checklist below preserve the original scope discussion. Live campaign comparisons and mandatory supplemental checks remain outside the shipped demonstration. [0008](../0008-framework-improvement.md) remains open for framework improvements.

## Original proposal

**Decision requested** Endorse the separation between discovery, measurement and acceptance. Start with a synthetic, CPU-only demonstration of measurement proposals. Review shadow results before enabling automatic promotion of supplemental checks.

## Executive summary

A campaign can outgrow its original benchmark. Once every candidate passes the same easy examples, the director needs a way to discover what the benchmark misses. Giving a worker control over both a candidate and its passing criteria would reward changes that make the benchmark easier.

Let workers propose experiments freely within their allowance. Give the **analist** a separate Codex turn to test whether new measurements are informative, reproducible and aligned with the original goal. The analist leads validation. Promotion to Tier 2 requires explicit agreement from both the analist and the mastermind. The controller verifies their decisions and enforces human-approved requirements before recording promotion. Keep the original objective, mandatory guarantees and authority to publish under explicit human control.

Routine evolution should be automatic. A campaign could add new test cases, detect an overlooked regression, validate a better benchmark alongside the old one and adopt it within a previously approved scope. A change to the meaning of success, a new privileged executable or a request for more resources still needs review. If validation fails, keep the last trusted method and record what went wrong.

The first release should prove that an agent can request a useful new measurement, learn from it and continue its investigation **without gaining any new way to pass a candidate**.

## Current behaviour and problem

[PR #39](https://github.com/scrungus-homelab/arc/pull/39) introduced a campaign research graph, queued investigations, report-only work and reusable rejected implementations. The [research director](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/docs/research-director.md) can adapt the research plan. Its options for independent measurements are narrower.

At `84e47c9`, the live controller checks a reviewed evaluator image and campaign policy in [live.py](https://github.com/scrungus-homelab/arc/blob/84e47c9/arc_lab/controller/live.py). It reconstructs a candidate from an approved snapshot and scoped changes. A report without an implementation skips grading. A bound grade returns `passed`, `failed` or `measured` with evidence. Only a passing grade can proceed to the research publication checks. [GPU seed batches](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/docs/projects.md#independent-gpu-seed-batches) already support multiple Jobs for a measurement-only result.

A new failure mode can therefore be described in a worker report long before the campaign can independently measure it. Requiring a manual grader rewrite for every question makes discovery expensive. Allowing a candidate to supply its own trusted grading code destroys independence.

### What changed since the original proposal?

The [controller schema](https://github.com/scrungus-homelab/arc/blob/84e47c9/arc_lab/controller/schema.sql) allows one primary review per operation. A retained implementation records its base and changes. Measure that exact pair in a separate activity. If the base cannot be reconstructed and verified, return an unavailable result. Never silently apply the changes to today's tip.

The controller captures a report before it finishes checking the turn's reservation. A finished report can therefore survive an overrun. Keep the observation for audit and require successful settlement within the allowance before admitting new work. Existing recovery for a grade already owed on a patch does not authorise an optional diagnostic.

| Related work | Consequence for 0001 |
| --- | --- |
| [0004 · MCP coordination](0004-agent-directed-context.md) | Merged on main at the reviewed revision. Extend the existing turn-bound role checks, retry handling and pending writes. |
| [0003 · Concurrent research](../0003-concurrent-research.md) | Give each measurement its own identity and CPU reservation. Start serially. Later the same activity can run independently without holding an inference slot. Only the mastermind directs follow-up work. |
| [0002 · Campaign knowledge](../0002-campaign-knowledge.md) | Publish a bounded finding linked to its receipt and scope. Curated claims, copied files and worker observations cannot certify a measurement. No knowledge backend is required. |
| [0006 · Personal deployments](../0006-multi-tenancy.md) | Resolve proposals, allowances, runners and evidence inside the authenticated deployment and campaign. Reject foreign references even when local IDs coincide. Trust is local to the deployment. |
| [0005 · Dashboard](0005-ui-overhaul.md) | Use the existing research graph to distinguish a request, a diagnostic and a primary grade. Exclude diagnostic outcomes from pass rates and count their cost separately. |

### Scope

Start on the live PostgreSQL controller with [mounted-v1](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/docs/projects.md#mounted-workspace-v1). Preserve the existing primary grader, campaign approval, resource accounting and Git leases. Leave the legacy SQLite adapters, inline protocol and production promotion workflow unchanged. Do not introduce a second scheduler or a permanently running model.

## Worked example

A synthetic lookup campaign aims to reduce comparisons while returning correct answers for every supported input. Its original benchmark contains only sorted inputs. A fast candidate silently assumes sorted order.

1. A worker suspects the blind spot and proposes shuffled and duplicate-heavy workloads. It may run its own diagnostic and attach a report. The report is an attributed claim.
2. In the first milestone the controller runs a pinned, approved workload generator and oracle on the baseline and candidate. It stores a paired measurement. A counterexample becomes a new investigation. The worker cannot certify the result.
3. In later milestones the analist proposes a versioned test distribution. Before validation, it records the expected failure, controls, sampling rule, cost limit and what evidence would refute the proposal.
4. A separate validation run replays known-correct, known-broken and previously rejected implementations. It tests fresh protected examples and runs the new method alongside the incumbent without changing any verdict.
5. If the agreed gates pass, the controller activates the extra correctness check for **future** candidates within its approved scope. The candidate that motivated the check must be graded afresh. Old results keep their original meaning.

If the product contract guarantees sorted inputs, the same experiment tests an unsupported case. Keep the observation, reject the proposed gate and explain why. A difficult test is useful only when it measures the actual objective.

## Evaluators as research objects

Implementation 57 identifies the candidate code. It does not identify the test. Give each evaluator a stable identity and immutable versions that agents can find, inspect, reuse and build on through the research graph. For example, a measurement could link implementation 57 and its baseline to version 3 of the shuffled lookup evaluator. A finding can then challenge that version across multiple implementations. A fix creates version 4 without changing earlier results.

Keep the specification, lineage, scope and links to runs discoverable. Expose only permitted metadata for protected evaluators. The controller owns the underlying version records, receipts and qualification decisions. A graph entry alone cannot confer authority. The first demonstration needs only a pinned recipe reference. General version management follows in milestone 2.

## Evaluator tiers

Keep three levels of authority. A campaign need not run three separate Jobs for every candidate.

| Tier | Who can change it? | What can the result do? |
| --- | --- | --- |
| Experimental | Workers can invent experiments and the analist can write and revise evaluator code in isolation. | Guide research, including shadow comparisons. No effect on acceptance. |
| Validated supplemental | The analist and mastermind must agree on the version and scope. The controller verifies the evidence against policy. | Supply supporting evidence. A check explicitly activated as mandatory can block future acceptance. It cannot grant a pass. |
| Human-approved primary (“final boss”) | Only a separately reviewed, human-approved revision can change the evaluator, its protected inputs or its passing rule. | A primary pass is always required for acceptance. No automated promotion, fallback or override can replace it. |

The lifecycle below tracks progress within these tiers. Promotion stops at the supplemental tier. If the analist finds a flaw in the primary evaluator, it can present a reproducer for human review. Keep the original verdict and record the concern separately.

### Who qualifies an experimental evaluator?

The analist defines the proposed scope and validation plan. The controller freezes the version and plan, runs independent checks against known correct and broken implementations and fresh protected cases, and compares the receipts to thresholds approved in advance. For example, reject a shuffled lookup test that catches the sorted-only bug but also rejects a correct implementation on duplicate keys.

After reviewing the results, the analist recommends promotion or explains the shortcomings. The mastermind reviews the evidence and records a separate decision on whether the evaluator is useful for the campaign. Both must explicitly endorse the same evaluator version, scope, evidence and policy. A changed proposal requires fresh agreement. Silence, disagreement or incomplete evidence leaves the evaluator in Tier 1.

The controller verifies both endorsements and all required checks before recording Tier 2 status. Even unanimous agreement cannot waive a failed check. If the policy cannot decide or a new executable would enter the trusted runner, refer it for human review. Qualification makes results usable as supporting evidence. Tier 2 is advisory by default. Only explicit human authorisation of a mandatory check followed by suite activation can give it blocking authority. Neither agent can promote a method alone or change the final boss.

### Two votes through MCP

Propose one tool, `evaluators.vote(request_id, proposal_id, decision, reason)`, for both promotion and permanent demotion. Each proposal fixes the action, campaign, evaluator version, scope, evidence digest, policy and expected current status. Show these to both voters. The controller derives the campaign and role from the authenticated turn. A worker cannot impersonate the analist by supplying a role or writing a graph node.

Reuse the MCP registry, API and pending writes in [the merged MCP implementation](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/mcp/operations.py). Its request IDs deduplicate retries within an attempt. For decisions across turns, store proposals and votes in controller PostgreSQL. Count at most one settled vote per campaign, proposal and role, with the reason and turn receipt. An MCP acknowledgement means pending. Count only successful turns within their allowance. A failed turn cannot consume a role’s vote.

Under a transaction lock, require one approval from each of `analist` and `mastermind`, recheck the frozen inputs and policy, and apply the transition exactly once. Neither two calls by one role nor a restart can manufacture consensus. On disagreement retain both reasons and the current tier. Either agent can commission further investigation. Reconsider on a new proposal with fresh votes. No routine human arbitration is required.

Either agent can flag an evaluator. A policy-defined integrity failure immediately suspends use without waiting for votes. Permanent demotion requires both approvals. Retain prior results and flag affected conclusions for review. Suspension of a mandatory check blocks acceptance until resolved.

### Who calls the final boss?

At `84e47c9`, the live controller normally proceeds from a worker implementation to grading. In the proposed opt-in workflow, retain exploratory candidates without automatically grading them. The mastermind nominates a promising implementation when ready. Close the exploratory operation without holding an inference slot and give the nomination its own review operation linked to the original implementation.

The controller verifies the exact candidate, current base, approval and suite before spending resources. A missing, failed, stale or measurement-only result cannot permit acceptance or merge. If the base changes, require a compatible candidate and fresh grade. A pass still requires all mandatory checks and publication safeguards. Production promotion retains separate human review. Keep existing grading unchanged in the first demonstration and for campaigns that do not opt in.

## Who can change what?

| Layer | Owner | Automatic changes allowed | Boundary |
| --- | --- | --- | --- |
| Research constitution | Human-approved product policy | None during an allowance | Objective, valid inputs, hard constraints, protected anchor checks, acceptance rule, resource ceilings and escalation rules |
| Validated methods | Controller enforcing policy and joint endorsement for promotion | Qualify or replace methods by consensus within scope. Suspend unsafe methods under policy | No new privileges, weaker mandatory checks or changes to objective semantics |
| Experimental methods | Workers and analist | Propose diagnostics, cases, analyses and replications | Untrusted outputs can guide planning only |

The constitution should be a small versioned section of the reviewed product policy. Identify each objective and invariant by stable ID. Specify metric units, direction, population, tolerances, fixed reference checks and which method families may evolve. Define a bounded allowance for methodology work inside the campaign budget. Absence of this section preserves existing behaviour.

**Three distinct permissions matter.** A method can inform planning, contribute a required check, or supply evidence to a preapproved decision rule. Supporting metrics never silently become optimisation targets. A new check cannot grant a pass on its own. A candidate is eligible only when the existing primary verdict passes, all mandatory checks for the frozen policy pass, evidence is complete and all existing publication checks still hold.

### Preserve the approval boundary

[control.py](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/control.py) checks the campaign approval binding against the reviewed policy. Keep that check. Bind an optional evolution policy, its allowed method families, trusted runner digests, qualification thresholds and update rules to the approval. An enabled policy initially requires a fresh approval.

Within those rules, the controller may advance a separate, append-only sequence of **evaluation suites**. Each suite lists exact method versions and their permitted uses. Pin a suite to the operation before dispatch. Record the approving policy digest, prior suite, validation evidence and reason for every transition. Never rewrite the campaign approval to fit a proposed suite.

For the initial design, activate acceptance-affecting suites only at a drained boundary. Compare the expected suite revision and approval binding under the campaign lock. Reject stale transitions. If a method is suspended during a run, block affected publication and reconcile the original receipt. Never substitute a newer suite into an in-flight measurement.

## Research and methodology loops

The mastermind acts as research director and prioritises questions. Workers investigate them. The analist is a separately prompted, metered Codex turn that investigates the quality of an evaluation. It can propose tests and critique a method, but cannot edit trusted policy, select protected examples, grant trust or publish. Charge the campaign for inference through its normal slot and ledger. Track analist usage separately from worker efficiency. The current turn schema only admits `mastermind` and `worker`. Before milestone 3, decide whether to extend role checks, dispatch, tool permissions, receipts and usage reporting or run a restricted worker task with an explicit purpose. Distinct prompts alone do not establish independence.

The mastermind can commission a review. Also wake the analist on a recorded concern, repeated saturation, disagreement with protected anchors, excessive variance or contradictory campaign claims. Under [0002](../0002-campaign-knowledge.md), investigate whether a claim still holds and attach evidence, limitations and a proposed correction to its history. Leave adoption to the campaign knowledge process. Coalesce repeated events by method version and concern. Bound calls, compute and protected validation attempts. If the allowance is exhausted, leave a visible pending investigation. Avoid a recurring loop in which every methodology report triggers another review.

An analist should produce a falsifiable validation plan. State the suspected blind spot, measurement definition, supported population, expected positive and negative controls, known limitations, required replication, stopping rule and comparison against the incumbent. Include a null outcome in which the incumbent remains preferable.

### How the analist gives feedback

The analist may independently challenge the mastermind’s strategy, including repeated work and neglected alternatives. It may commission methodology workers through the shared scheduler within its allocated budget. The mastermind retains campaign priorities. Limit the analist’s queue authority to methodology investigations. It cannot reprioritise unrelated work.

1. Record a finding against the relevant investigation, claim, evaluator version or implementation. Include evidence links, scope, uncertainty, a suggested action and what would resolve the concern.
2. Surface a short summary in the mastermind’s next briefing. Under 0003, a material contradiction can request an earlier planning turn. Coalesce duplicate findings. The mastermind can queue a replication, change priorities or defer with a reason.
3. Show relevant findings when workers inspect affected objects through 0004 MCP or start related work. Active workers can retrieve updates without rewriting their assignments. Keep protected examples private.
4. Link the response and follow-up evidence back to the finding. Under 0002 propose a claim revision if warranted. A critique alone changes neither a verdict nor a trusted claim.

### Method lifecycle

| State | Evidence required to enter | Effect |
| --- | --- | --- |
| Proposed | Attributed proposal linked to an objective and investigation | Review and deduplicate |
| Experimental | Valid specification, allowed runner and reserved resources | Diagnostics only |
| Shadow | Frozen validation plan and passed basic controls | Run beside the incumbent, with no effect on acceptance |
| Validated | Independent replay, protected checks, reproducibility and cost gates pass. Analist and mastermind both endorse the version and scope | Trusted supporting evidence within recorded scope |
| Acceptance eligible | Approved policy explicitly permits that use and a new suite is activated | Participate in the specified rule for future candidates |
| Suspended or superseded | Drift, integrity failure, withdrawal or replacement | Exclude from new decisions, retain evidence for audit |

A rejected proposal retains its evidence and reason. A changed specification creates a new immutable version and starts qualification again. Validation does not transfer automatically across datasets, products, runners or materially different hardware. The same method can be valid for one population and unsuitable for another.

### Validate the evaluator

Freeze the plan before seeing protected results. Product policy supplies the thresholds and sample sizes. Do not hard-code one statistical rule for every domain.

- **Controls.** Require known-good cases to succeed and known-bad cases to fail. Include a trivial always-pass method, a method that always fails and one that omits difficult cases. Reject all three.
- **Replay.** Compare paired outcomes on a preselected mix of baselines, accepted and rejected candidates, including unrelated implementation families. Distinguish a legitimate correction to an old benchmark from unexplained disagreement. Historical agreement alone is insufficient.
- **Independence.** Keep a protected validation partition separate from discovery and shadow tuning. Limit queries across related proposals, expose bounded aggregate feedback and retire exposed cases. A method generated after inspecting a candidate needs fresh confirmatory evidence before affecting that candidate.
- **Reproducibility.** Record environment, dataset digest, seeds, repetitions, uncertainty and missing trials. Enforce the registered stopping rule. Treat missing, invalid or incomplete observations as inconclusive. Never select only the best run.
- **Alignment.** Compare with original anchors and prior suites on common candidates. Watch for improving proxy metrics alongside flat or deteriorating objective measures. Suspend affected use when policy limits are breached.
- **Utility.** Require a measurable benefit such as detecting a known blind spot, reducing noise or maintaining coverage at lower cost. Include validation cost in the comparison.

After joint endorsement and controller verification, automatically add supplemental checks or replace a designated supplemental benchmark only inside its approved family and equivalence constraints. Keep the original anchors available for periodic replay. Escalate unresolved disagreements involving mandatory guarantees, changes in scope or thresholds, removal of mandatory protections and any trust-boundary change. A discrepancy should create research work, never an easier fallback grade.

## Proposed implementation contract

The names and payloads below are illustrative. No controller API or schema is changed by this document.

### Request and execution

The synthetic worker MCP tool `measurements.propose` takes the following arguments. It stages a request. The controller derives campaign and investigation from the bound turn, and recipe family and objective from approved policy. See the [experimental contract](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/docs/projects.md#adaptive-lookup-measurements-experimental).

```json
{
  "request_id": "lookup-57-shuffled",
  "implementation": 57,
  "size": 256,
  "hypothesis": "The candidate assumes its input is sorted.",
  "falsifier": "The candidate matches the oracle across the registered shuffled sample."
}
```

Retry a lost response with the same request ID and arguments within the attempt. Reject changed arguments under the same ID. Across attempts, deduplicate by logical measurement identity. A new request ID alone cannot buy another trial.

1. Resolve both references inside the campaign. Verify their node types, provenance, approved scope and compatibility with the referenced implementation base. Reject missing, foreign or stale references. Derive author, policy, runner, resources and trust from controller state.
2. Validate a closed schema and product-defined parameter ranges. Reject unknown fields, commands, executable paths, arbitrary images, holdout selectors and requested verdicts. Record invalid proposals as diagnostics without discarding the original report.
3. Link the proposal to the report. Leave failed, unknown or over-budget turns ineligible. After successful settlement, atomically recheck the campaign is running, approval and package pins still match, and both the diagnostic allowance and CPU capacity are available before reserving work. A separate bounded controller step can reserve a measurement for an existing implementation even when the proposing turn supplied no new patch. Keep the primary review path unchanged.
4. Reconstruct the approved base and candidate through existing mounted handoffs. Execute in a separate attempt with read-only inputs, bounded outputs, network isolation and no controller credentials. No agent-generated program enters the trusted grader or sees protected data.
5. Verify the bound receipt and complete sample inventory. Store the measurement, cost and graph event once. Return a safe summary to the director. A measurement-only result cannot set a primary verdict, create an acceptance node or advance Git.

Workers may write and execute arbitrary experimental code on permitted inputs within their allocated sandbox resources without asking the mastermind. The analist may develop experimental evaluators under the same isolation rules. Preserve their code and results as attributed evidence. The recipe request above covers independent reruns of supported experiments only. For a novel executable, a successful sandbox run does not authorise installing it in the trusted runner. To avoid manual updates for routine experiments, invest in reusable, parameterised product primitives such as workload generators, sampling plans and metric reductions. New trusted executable code still follows package review, image pinning and registration. Automatic qualification applies to recipes inside the approved envelope.

### Identity, evidence and storage

Use additive PostgreSQL records alongside [the existing schema](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/schema.sql). Suggested logical records follow. Physical tables can be consolidated if the integrity constraints remain explicit.

| Record | Required information |
| --- | --- |
| Method version | Canonical specification digest, parent version, objective, scope, product package, runner digest, data revision, author and limitations |
| Validation plan | Method and incumbent versions, frozen controls and partition references, sample plan, thresholds, budget, registration time and policy digest |
| Measurement | Campaign, operation, investigation, implementation digest, base, method, suite, input manifest, environment, seed plan, attempt, Job UID, evidence digest, costs and completion status |
| Qualification decision | Version, scope, plan, evidence references, policy, both role decisions with reasons and turn receipts, permitted uses, verdict and controller identity |
| Suite revision | Campaign, approval binding, previous revision, methods, required checks, activation time and revocation history |

Separate semantic identity from runtime identity. Hash canonical, versioned recipe data and its dependencies for method identity. Deduplicate execution by deployment, campaign, originating investigation, candidate, method, sample plan and explicit replication ID. A Job retry is not a new replication. Bind every receipt to its sealed request and original attempt. Store raw artifacts in the existing protected evidence store. Never expose holdout inputs, full private logs or raw protected measurements through graph recall.

Link proposals, methods, measurements, counterexamples and superseding decisions to their sources. Use controller-owned records for trust. [Graph proposals](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/graph.py) accept flexible node kinds, so extend the existing reserved list to cover authenticated measurement records and validate author and backing receipt on reads. A graph label alone must carry no authority. Keep diagnostic, shadow and acceptance series visually distinct and mark suite changes on trend charts.

### Implementation map

| Area | Starting points and expected change |
| --- | --- |
| Policy and admission | [control.py](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/control.py), [live.py](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/live.py), [enrollment.py](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/enrollment.py). Validate opt-in policy and pin the approved suite. Check current qualification work before adding another admission path. |
| Research interface | [graph.py](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/graph.py), [recall.py](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/recall.py). Stage the MCP request, link evidence and project bounded summaries. Keep method trust outside agent-writable state. |
| Execution and recovery | [dispatch.py](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/dispatch.py), [mounted.py](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/mounted.py), [batches.py](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/batches.py). Reuse attempt identities, sealing and reconciliation. Keep auxiliary measurements separate from the single primary review per operation. |
| Acceptance | [live.py](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/live.py), particularly `advance` and `publish`. Preserve the primary verdict and stale-tip checks. Later add an independently tested suite decision before any publication side effect. |
| Product boundary | [Project API](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/docs/projects.md). ARC owns protocol, accounting and provenance. A reviewed product package owns the objective, recipe families, fixtures, protected datasets, oracle, metrics and constraints. Infrastructure owns image admission and resource isolation. |

## Failure handling, migration and rollback

- Start disabled. Migrate under the existing lock and rehearse twice on disposable PostgreSQL. Preserve all prior approvals, review rows, receipts, costs, accepted tips and historical measurements. Never retroactively qualify evidence. Verify the disabled path preserves existing policy digests and request bytes.
- Reconcile by operation, measurement, attempt, manifest and Job identity after restart. Replaying a receipt must not spend twice, emit two findings or publish twice. Stop on unknown charges or mismatched identity. A pause prevents new dispatch. Keep partial measurements visible as incomplete.
- A failed diagnostic cannot grant or withdraw a primary pass. A missing required check blocks acceptance. A compromised trusted runner or ambiguous approval pauses affected work. Existing GPU seed batches stay measurement-only, with their current resource and overlap restrictions.
- To roll back, pause dispatch, drain or reconcile attempts, suspend the suspect method and record a new suite revision pointing to the last eligible compatible suite. If none exists, stay paused for review. Flag affected conclusions and queue revalidation. Preserve the old Git history and evidence. Never silently reverse an accepted commit or skip a mandatory check.
- Keep application release, policy approval, campaign start, budget and production promotion separate. Follow the [release checklist](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/docs/controller-validation.md) and [research integration rules](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/docs/research-integration.md).

## Alternatives and trade-offs

| Approach | Benefit | Cost |
| --- | --- | --- |
| Fixed evaluator for the entire campaign | Simple comparisons and audit | Blind spots persist until someone intervenes |
| The candidate author can change its grader | Fast adaptation | A favourable score can come from changing the test |
| Another model approves the grader | Useful critique | Shared model biases and access to the same evidence undermine independence |
| Bounded evolution with protected anchors | Routine adaptation with reproducible decisions | Requires curated controls, extra compute and version-aware comparisons |

## Delivery milestones and acceptance tests

The local prototype exercises all four areas with one sealed synthetic recipe. An analist is a controller-assigned, restricted worker turn. Tier 2 is advisory only. The serial demonstration uses the report operation’s unused grade workspace for a separate diagnostic attempt, with a separate measurement record. A nomination uses a later mastermind operation. These choices avoid adding a second scheduler. The checklist below requires PostgreSQL and isolated Linux validation before release.

### 1. First PR — CPU measurement only

Begin with a clean checkout of current ARC. Recheck active work on campaign qualification, enrollment and mounted dispatch. Trace one synthetic candidate through `graph.capture`, `live.candidate`, `advance` and `publish`. Write a failing test proving a worker cannot assert a trusted measurement. Reconcile with the 0004 tool registry and pending writes before wiring the worker interface. Define the proposed MCP tool and measurement receipt in the project API before changing producers or consumers.

Implement one opt-in synthetic lookup recipe, one existing implementation reference and one independent CPU measurement. Use a deterministic fixture, disposable PostgreSQL, isolated mounted execution and a temporary Git repository. No product enrollment, live subscription, analist, GPU work, suite promotion or production deployment is needed.

- [ ] A report-only worker requests the shuffled-input measurement for a retained candidate. The director sees the resulting counterexample and can queue a follow-up.
- [ ] A correct implementation agrees with the oracle. An implementation assuming sorted input fails on a known shuffled case. Both produce evidence. Neither result changes the primary verdict or research tip.
- [ ] A forged verified node, cross-campaign ID, unapproved family, out-of-range parameter, changed digest or attempted executable override cannot create trusted evidence.
- [ ] Replay an identical MCP write, conflict on changed arguments and repeat under a new ID. Dispatch at most once. A failed turn, unknown usage or a finished report exceeding its reservation dispatches nothing.
- [ ] Move the research tip between request and execution. Measure only the original verified pair or report it unavailable. Reject a foreign deployment reference. Confirm diagnostics leave primary grade counts unchanged.
- [ ] Restart before dispatch, after Job creation and after collection. Demonstrate one charge, one measurement and one graph event. Unknown execution blocks replay. Exercise pause and budget exhaustion.
- [ ] With the feature absent, existing mounted grading, report-only turns, seed batching, approvals and publication pass unchanged.

Extend [graph tests](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/tests/test_research_graph.py), [live controller tests](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/tests/test_live_controller.py), [mounted tests](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/tests/test_mounted.py) and [exploration fixtures](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/tests/test_exploration.py). Run on Linux with the prerequisites in [AGENTS.md](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/AGENTS.md) and the [synthetic rehearsal](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/runner/exploration/README.md). Record the tested revisions, commands, expected and actual results, evidence references and skipped gates. A mocked runner alone does not establish isolation.

### 2. Registry and shadow runs

Add immutable method versions, paired replay and side-by-side results. Prove an always-pass, always-fail or selectively reporting method cannot qualify. Demonstrate that shadow results have no authority and that historical comparisons identify the suite used. Track added cost, missed regressions and false alarms per method.

### 3. Methodology research

Add the event-triggered analist and precommitted validation plans. Simulate saturation, a useful corrective benchmark, misleading proxies and a disputed historical result. Demonstrate bounded retries, protected feedback, no self-approval and a valid decision to retain the incumbent. Compare with a fixed evaluator under equal total budgets, including qualification costs.

Verify that methodology assignments respect their budget and cannot reorder unrelated work. Test that a strategy critique reaches the mastermind and affected workers, that a deferred finding retains its rationale and that no feedback path changes a grade or exposes protected examples.

### 4. Bounded automatic promotion

Test that a worker cannot vote, a failed turn has no vote, a restart between votes preserves the first decision and demotion requires both roles even after automatic suspension. Verify that either endorsement alone, a duplicated endorsement from one role, disagreement, stale evidence or failed checks prevent promotion. With both endorsements and passing checks, replay the decision and confirm exactly one promotion. Test that an unselected candidate consumes no primary grade, a repeated nomination cannot duplicate an active review and a changed base invalidates the prior pass. Run a separate review before enabling this milestone. Demonstrate an allowed supplemental check activating at a drained boundary without a human edit. Test a simultaneous stale promotion, attempted objective change, suspension during evaluation, protected data exhaustion, rollback and fresh grading. Verify that no pathway can convert a measurement-only GPU result into a pass. Rehearse with a synthetic campaign before any product opt-in.

### Local validation on 2026-12-24

The [mounted rehearsal](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/docs/projects.md#rehearse-adaptive-grading-locally) exercised implementation `885a0d0` with PostgreSQL 16 and the Linux ARM64 example image `sha256:5b3812862c40502537076eda609e8fe5269eb3f096f004de91d9308e1be7a302`. All seven adaptive tests passed. The [tests](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/tests/test_mounted.py) check one measurement charge after recovery, two votes, disagreement, pause, unknown dispatch, forged results and suspension on a failed control.

In a separate 258-case run of the same image, indexed lookup returned zero errors and sorted-only lookup returned 254. As expected, both diagnostics reported measurements. The primary evaluator passed indexed lookup and failed sorted-only lookup. Only the passing nomination advanced the disposable research branch. Product main stayed unchanged.

Linux socket denial passed for the evaluator and its child process. This rehearsal used scripted agent turns and simulated Kubernetes Job delivery. Target namespace admission, live scheduling, comparative campaign performance and mandatory supplemental checks remain unverified.

## Open questions and decision record

### Campaign improvement and possible ARC improvements

The immediate purpose of process analysis is to improve this campaign. For example, if repeated attempts consume most of its budget, the analist can compare retries with fresh investigations and recommend a local change to the mastermind. Keep the evidence, findings and decisions in the campaign graph. A result in one campaign does not justify changing ARC defaults.

[0008](../0008-framework-improvement.md) covers the separate framework improvement workflow. If a finding suggests a reusable framework issue, draft a private candidate for review. Keep its link to the source finding inside the campaign. Recreate the behaviour from scratch with bundled synthetic inputs in a clean ARC checkout. For example, test whether repeated retries starve a queued investigation under a fixed allowance. Only a reviewed, reproducible synthetic example, expected behaviour, observed result and proposed framework change should leave the campaign. Exclude raw traces, identifiers, product code, prompts, datasets and campaign-specific results. Require explicit approval before sharing. No automatic export, cross-campaign retrieval or framework modification is part of 0001.

### Decisions for the first demonstration

The following choices remain open. The resource limits here are examples for the synthetic demonstration.

Workers control their allocated sandbox resources. Requests for additional resources go to the mastermind for prioritisation within the approved campaign limits. For separately scheduled independent runs, the demonstration proposes one automatic reservation after successful settlement. If the allowance is exhausted, leave the request pending. Neither agent can raise the ceiling. Track inference usage separately from execution resources.

| Decision | Suggested starting point | Trade-off |
| --- | --- | --- |
| Which implementations qualify? | One retained implementation from the same campaign with a verifiable base. | Historical replay costs storage. Restricting requests to the current base would miss older rejected work. |
| How much work is allowed? | One paired CPU run per investigation in the demonstration, with explicit resource limits and no automatic replications. | A single counterexample can demonstrate a bug. A clean sample cannot establish general correctness. |

### Decisions before later milestones

- Should the analist have a dedicated role or a restricted worker task? Prefer a dedicated role if it needs different permissions. Either way, require independent validation and deny access to protected cases.

- Which supplemental method families have equivalence criteria strong enough for automatic replacement? Start with additive checks and keep all original anchors mandatory.
- How much validation cost should a campaign reserve? Require explicit product limits and report the opportunity cost before choosing defaults.
- How much protected feedback is safe for each product? Begin with coarse outcomes and a finite query allowance. Require review when the protected pool is exhausted.
- What evidence would justify adoption? Compare independently confirmed improvements, regressions missed, false rejections and compute cost against a fixed suite. Higher scores on the new metric alone are insufficient.

**2026-12-22** — Proposed for discussion. No implementation, rollout or automatic acceptance authority has been approved by this document.

**2026-12-24** — Renamed the role to **analist**. Revised the proposed interface and settlement checks after reviewing main and the separate MCP implementation. The proposal remains open.

**2026-12-24 — Design direction agreed in discussion.** Support event-driven and mastermind-requested analist reviews, novel worker experiments, isolated experimental evaluator development, investigation of knowledge reliability, and configurable methodology limits with separate accounting. Allow automatic adoption within reviewed supplemental policy after independent validation. Humans retain authority over the primary evaluator, objectives, mandatory guarantees, privileges, resource ceilings and production promotion. Broader strategy review and who may commit compute remain open. This records design intent only.

**2026-12-24 — Follow-up decisions.** The analist may independently critique strategy. Workers may run experimental code autonomously within allocated sandbox resources. The mastermind chooses when to nominate promising candidates for the human-approved primary evaluator. Passing it remains mandatory for acceptance and merging. The feedback mechanism and qualification procedure above are proposed designs.

**2026-12-24 — Tier 2 consensus.** The analist leads qualification. The analist and mastermind must both endorse promotion. ARC independently enforces minimum requirements. Within the approved scope this can proceed without a human turn.

**2026-12-24 — Governance decisions.** Tier 2 is advisory by default. Record disagreements without routine human escalation. Either role can flag or investigate a concern. Suspend on integrity failures and require consensus for permanent demotion. The analist may commission workers within the methodology allowance. The two-vote MCP design builds on 0004, now merged into main.
