# 0001 — Adaptive evaluators with a protected research objective

**Status** Proposed · **Date** 2026-12-22 · **Baseline** `591157c3e93c`

**Decision requested** Endorse the separation between discovery, measurement and acceptance. Start with a synthetic, CPU-only demonstration of measurement proposals. Decide on automatic promotion after observing shadow results.

## Executive summary

A campaign can outgrow its original benchmark. Once every candidate passes the same easy examples, the director needs a way to discover what the benchmark misses. Giving a worker control over both a candidate and its passing criteria would reward changes that make the benchmark easier.

Let workers propose experiments freely within their allowance. Give a separate Codex role, the **methodologist**, responsibility for testing whether new measurements are informative, reproducible and aligned with the original goal. Let a trusted controller decide which measurements may influence acceptance using rules approved before it sees the results. Keep the original objective, mandatory guarantees and authority to publish under explicit human control.

Routine evolution should be automatic. A campaign could add new test cases, detect an overlooked regression, validate a better benchmark alongside the old one and adopt it within a previously approved scope. A change to the meaning of success, a new privileged executable or a request for more resources still needs review. If validation fails, keep the last trusted method and record what went wrong.

The first release should prove that an agent can request a useful new measurement, learn from it and continue its investigation **without gaining any new way to pass a candidate**.

## Current behaviour and problem

[PR #39](https://github.com/scrungus/arc/pull/39) introduced a campaign research graph, queued investigations, report-only work and reusable rejected implementations. The [research director](../docs/research-director.md) can adapt the research plan. Its options for independent measurements are narrower.

At the baseline revision, the live controller checks a reviewed evaluator image and campaign policy in [live.py](../arc_lab/controller/live.py). It reconstructs a candidate from an approved snapshot and scoped changes. A report without an implementation skips grading. A bound grade returns `passed`, `failed` or `measured` with evidence. Only a passing grade can proceed to the research publication checks. [GPU seed batches](../docs/projects.md#independent-gpu-seed-batches) already support multiple Jobs for a measurement-only result.

A new failure mode can therefore be described in a worker report long before the campaign can independently measure it. Requiring a manual grader rewrite for every question makes discovery expensive. Allowing a candidate to supply its own trusted grading code destroys independence.

### Scope

Start on the live PostgreSQL controller with [mounted-v1](../docs/projects.md#mounted-workspace-v1). Preserve the existing primary grader, campaign approval, resource accounting and Git leases. Leave the legacy SQLite adapters, inline protocol and production promotion workflow unchanged. Do not introduce a second scheduler or a permanently running model.

## Worked example

A synthetic lookup campaign aims to reduce comparisons while returning correct answers for every supported input. Its original benchmark contains only sorted inputs. A fast candidate silently assumes sorted order.

1. A worker suspects the blind spot and proposes shuffled and duplicate-heavy workloads. It may run its own diagnostic and attach a report. The report is an attributed claim.
2. The controller runs a pinned, approved workload generator and oracle on the baseline and candidate. It stores a paired measurement. A counterexample becomes a new investigation. The worker cannot certify the result.
3. The methodologist proposes a versioned test distribution. Before validation, it records the expected failure, controls, sampling rule, cost limit and what evidence would refute the proposal.
4. A separate validation run replays known-correct, known-broken and previously rejected implementations. It tests fresh protected examples and runs the new method alongside the incumbent without changing any verdict.
5. If the agreed gates pass, the controller activates the extra correctness check for **future** candidates within its approved scope. The candidate that motivated the check must be graded afresh. Old results keep their original meaning.

If the product contract guarantees sorted inputs, the same experiment tests an unsupported case. Keep the observation, reject the proposed gate and explain why. A difficult test is useful only when it measures the actual objective.

## Who can change what?

| Layer | Owner | Automatic changes allowed | Boundary |
| --- | --- | --- | --- |
| Research constitution | Human-approved product policy | None during an allowance | Objective, valid inputs, hard constraints, protected anchor checks, acceptance rule, resource ceilings and escalation rules |
| Validated methods | Controller applying approved policy | Qualify, suspend and replace methods within a defined scope | No new privileges, weaker mandatory checks or changes to objective semantics |
| Experimental methods | Workers and methodologist | Propose diagnostics, cases, analyses and replications | Untrusted outputs can guide planning only |

The constitution should be a small versioned section of the reviewed product policy. Identify each objective and invariant by stable ID. Specify metric units, direction, population, tolerances, fixed reference checks and which method families may evolve. Define a bounded allowance for methodology work inside the campaign budget. Absence of this section preserves existing behaviour.

**Three distinct permissions matter.** A method can inform planning, contribute a required check, or supply evidence to a preapproved decision rule. Supporting metrics never silently become optimisation targets. A new check cannot grant a pass on its own. A candidate is eligible only when the existing primary verdict passes, all mandatory checks for the frozen policy pass, evidence is complete and all existing publication checks still hold.

### Preserve the approval boundary

[control.py](../arc_lab/controller/control.py) checks the campaign approval binding against the reviewed policy. Keep that check. Bind an optional evolution policy, its allowed method families, trusted runner digests, qualification thresholds and update rules to the approval. An enabled policy initially requires a fresh approval.

Within those rules, the controller may advance a separate, append-only sequence of **evaluation suites**. Each suite lists exact method versions and their permitted uses. Pin a suite to the operation before dispatch. Record the approving policy digest, prior suite, validation evidence and reason for every transition. Never rewrite the campaign approval to fit a proposed suite.

For the initial design, activate acceptance-affecting suites only at a drained boundary. Compare the expected suite revision and approval binding under the campaign lock. Reject stale transitions. If a method is suspended during a run, block affected publication and reconcile the original receipt. Never substitute a newer suite into an in-flight measurement.

## Research and methodology loops

The director prioritises research questions. Workers investigate them. The methodologist is a separately prompted, metered Codex turn that investigates the quality of an evaluation. It can propose tests and critique a method, but cannot edit trusted policy, select protected examples, grant trust or publish. Use the existing inference slot and ledger. Distinct prompts alone do not establish independence.

Wake this role on a recorded concern, repeated saturation, disagreement with protected anchors, excessive variance or a scheduled audit. Coalesce repeated events by method version and concern. Bound calls, compute and protected validation attempts. If the allowance is exhausted, leave a visible pending investigation. Avoid a recurring loop in which every methodology report triggers another review.

A methodologist should produce a falsifiable validation plan. State the suspected blind spot, measurement definition, supported population, expected positive and negative controls, known limitations, required replication, stopping rule and comparison against the incumbent. Include a null outcome in which the incumbent remains preferable.

### Method lifecycle

| State | Evidence required to enter | Effect |
| --- | --- | --- |
| Proposed | Attributed proposal linked to an objective and investigation | Review and deduplicate |
| Experimental | Valid specification, allowed runner and reserved resources | Diagnostics only |
| Shadow | Frozen validation plan and passed basic controls | Run beside the incumbent, with no effect on acceptance |
| Validated | Independent replay, protected checks, reproducibility and cost gates pass | Trusted supporting evidence within recorded scope |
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

Automatically add checks or replace a designated, replaceable benchmark only inside its approved family and equivalence constraints. Keep the original anchors available for periodic replay. Escalate unresolved disagreements, changes in scope or thresholds, removal of mandatory protections and any trust-boundary change. A discrepancy should create research work, never an easier fallback grade.

## Proposed implementation contract

The names and payloads below are illustrative. No controller API or schema is changed by this document.

### Request and execution

Start with a constrained recipe understood by an already reviewed runner. This example is a new action in the optional `.arc-actions.json` array. The IDs belong to a synthetic campaign.

```json
[
  {
    "kind": "propose_measurement",
    "objective_id": "lookup.correctness",
    "investigation": 41,
    "implementation": 57,
    "family": "lookup.workload.v1",
    "parameters": {
      "distribution": "shuffled",
      "size": 256
    },
    "hypothesis": "The candidate assumes its input is sorted.",
    "falsifier": "The candidate matches the oracle across the registered shuffled sample."
  }
]
```

1. Resolve both references inside the campaign. Verify their node types, provenance, approved scope and compatibility with the referenced implementation base. Reject missing, foreign or stale references. Derive author, policy, runner, resources and trust from controller state.
2. Validate a closed schema and product-defined parameter ranges. Reject unknown fields, commands, executable paths, arbitrary images, holdout selectors and requested verdicts. Record invalid proposals as diagnostics without discarding the original report.
3. Persist the proposal and its graph links with receipt settlement. A separate bounded controller step can reserve a measurement for an existing implementation even when the proposing turn supplied no new patch. Keep the primary review path unchanged.
4. Reconstruct the approved base and candidate through existing mounted handoffs. Execute in a separate attempt with read-only inputs, bounded outputs, network isolation and no controller credentials. No agent-generated program enters the trusted grader or sees protected data.
5. Verify the bound receipt and complete sample inventory. Store the measurement, cost and graph event once. Return a safe summary to the director. A measurement-only result cannot set a primary verdict, create an acceptance node or advance Git.

Workers may prototype arbitrary diagnostic code in their existing sandbox on permitted inputs. To avoid manual updates for routine experiments, invest in reusable, parameterised product primitives such as workload generators, sampling plans and metric reductions. New trusted executable code still follows package review, image pinning and registration. Automatic qualification applies to recipes inside the approved envelope.

### Identity, evidence and storage

Use additive PostgreSQL records alongside [the existing schema](../arc_lab/controller/schema.sql). Suggested logical records follow. Physical tables can be consolidated if the integrity constraints remain explicit.

| Record | Required information |
| --- | --- |
| Method version | Canonical specification digest, parent version, objective, scope, product package, runner digest, data revision, author and limitations |
| Validation plan | Method and incumbent versions, frozen controls and partition references, sample plan, thresholds, budget, registration time and policy digest |
| Measurement | Campaign, operation, investigation, implementation digest, base, method, suite, input manifest, environment, seed plan, attempt, Job UID, evidence digest, costs and completion status |
| Qualification decision | Plan, evidence references, policy, permitted uses, verdict, reason and controller identity |
| Suite revision | Campaign, approval binding, previous revision, methods, required checks, activation time and revocation history |

Separate semantic identity from runtime identity. Hash canonical, versioned recipe data and its dependencies for method identity. Deduplicate execution by campaign, originating request, candidate, method, sample plan and explicit replication ID. A Job retry is not a new replication. Bind every receipt to its sealed request and original attempt. Store raw artifacts in the existing protected evidence store. Never expose holdout inputs, full private logs or raw protected measurements through graph recall.

Link proposals, methods, measurements, counterexamples and superseding decisions to their sources. Use controller-owned records for trust. [Graph proposals](../arc_lab/controller/graph.py) accept flexible node kinds, so reserve trusted kinds and validate author and backing receipt on reads. A graph label alone must carry no authority. Keep diagnostic, shadow and acceptance series visually distinct and mark suite changes on trend charts.

### Implementation map

| Area | Starting points and expected change |
| --- | --- |
| Policy and admission | [control.py](../arc_lab/controller/control.py), [live.py](../arc_lab/controller/live.py), [enrollment.py](../arc_lab/controller/enrollment.py). Validate opt-in policy and pin the approved suite. Check current qualification work before adding another admission path. |
| Research interface | [graph.py](../arc_lab/controller/graph.py), [recall.py](../arc_lab/controller/recall.py). Capture the action, link evidence and project bounded summaries. Keep method trust outside agent-writable state. |
| Execution and recovery | [dispatch.py](../arc_lab/controller/dispatch.py), [mounted.py](../arc_lab/controller/mounted.py), [batches.py](../arc_lab/controller/batches.py). Reuse attempt identities, sealing and reconciliation. Keep auxiliary measurements separate from the single primary review per operation. |
| Acceptance | [live.py](../arc_lab/controller/live.py), particularly `advance` and `publish`. Preserve the primary verdict and stale-tip checks. Later add an independently tested suite decision before any publication side effect. |
| Product boundary | [Project API](../docs/projects.md). ARC owns protocol, accounting and provenance. A reviewed product package owns the objective, recipe families, fixtures, protected datasets, oracle, metrics and constraints. Infrastructure owns image admission and resource isolation. |

## Failure handling, migration and rollback

- Start disabled. Migrate under the existing lock and rehearse twice on disposable PostgreSQL. Preserve all prior approvals, review rows, receipts, costs, accepted tips and historical measurements. Never retroactively qualify evidence. Verify the disabled path preserves existing policy digests and request bytes.
- Reconcile by operation, measurement, attempt, manifest and Job identity after restart. Replaying a receipt must not spend twice, emit two findings or publish twice. Stop on unknown charges or mismatched identity. A pause prevents new dispatch. Keep partial measurements visible as incomplete.
- A failed diagnostic cannot grant or withdraw a primary pass. A missing required check blocks acceptance. A compromised trusted runner or ambiguous approval pauses affected work. Existing GPU seed batches stay measurement-only, with their current resource and overlap restrictions.
- To roll back, pause dispatch, drain or reconcile attempts, suspend the suspect method and record a new suite revision pointing to the last eligible compatible suite. If none exists, stay paused for review. Flag affected conclusions and queue revalidation. Preserve the old Git history and evidence. Never silently reverse an accepted commit or skip a mandatory check.
- Keep application release, policy approval, campaign start, budget and production promotion separate. Follow the [release checklist](../docs/controller-validation.md) and [research integration rules](../docs/research-integration.md).

## Alternatives and trade-offs

| Approach | Benefit | Cost |
| --- | --- | --- |
| Fixed evaluator for the entire campaign | Simple comparisons and audit | Blind spots persist until someone intervenes |
| The candidate author can change its grader | Fast adaptation | A favourable score can come from changing the test |
| Another model approves the grader | Useful critique | Shared model biases and access to the same evidence undermine independence |
| Bounded evolution with protected anchors | Routine adaptation with reproducible decisions | Requires curated controls, extra compute and version-aware comparisons |

## Delivery milestones and acceptance tests

### 1. First PR — CPU measurement only

Begin with a clean checkout of current ARC. Recheck active work on campaign qualification, enrollment and mounted dispatch. Trace one synthetic candidate through `graph.capture`, `live.candidate`, `advance` and `publish`. Write a failing test proving a worker cannot assert a trusted measurement. Define the proposed action and measurement receipt in the project API before changing producers or consumers.

Implement one opt-in synthetic lookup recipe, one existing implementation reference and one independent CPU measurement. Use a deterministic fixture, disposable PostgreSQL, isolated mounted execution and a temporary Git repository. No product enrollment, live subscription, methodologist, GPU work, suite promotion or production deployment is needed.

- [ ] A report-only worker requests the shuffled-input measurement for a retained candidate. The director sees the resulting counterexample and can queue a follow-up.
- [ ] A correct implementation agrees with the oracle. An implementation assuming sorted input fails on a known shuffled case. Both produce evidence. Neither result changes the primary verdict or research tip.
- [ ] A forged verified node, cross-campaign ID, unapproved family, out-of-range parameter, changed digest or attempted executable override cannot create trusted evidence.
- [ ] Restart before dispatch, after Job creation and after collection. Demonstrate one charge, one measurement and one graph event. Unknown execution blocks replay. Exercise pause and budget exhaustion.
- [ ] With the feature absent, existing mounted grading, report-only turns, seed batching, approvals and publication pass unchanged.

Extend [graph tests](../tests/test_research_graph.py), [live controller tests](../tests/test_live_controller.py), [mounted tests](../tests/test_mounted.py) and [exploration fixtures](../tests/test_exploration.py). Run on Linux with the prerequisites in [AGENTS.md](../AGENTS.md) and the [synthetic rehearsal](../runner/exploration/README.md). Record the tested revisions, commands, expected and actual results, evidence references and skipped gates. A mocked runner alone does not establish isolation.

### 2. Registry and shadow runs

Add immutable method versions, paired replay and side-by-side results. Prove an always-pass, always-fail or selectively reporting method cannot qualify. Demonstrate that shadow results have no authority and that historical comparisons identify the suite used. Track added cost, missed regressions and false alarms per method.

### 3. Methodology research

Add the event-triggered methodologist and precommitted validation plans. Simulate saturation, a useful corrective benchmark, misleading proxies and a disputed historical result. Demonstrate bounded retries, protected feedback, no self-approval and a valid decision to retain the incumbent. Compare with a fixed evaluator under equal total budgets, including qualification costs.

### 4. Bounded automatic promotion

Run a separate review before enabling this milestone. Demonstrate an allowed supplemental check activating at a drained boundary without a human edit. Test a simultaneous stale promotion, attempted objective change, suspension during evaluation, protected data exhaustion, rollback and fresh grading. Verify that no pathway can convert a measurement-only GPU result into a pass. Rehearse with a synthetic campaign before any product opt-in.

## Open questions and decision record

- Which method families have equivalence criteria strong enough for automatic replacement? Start with additive checks and keep all original anchors mandatory.
- How much validation cost should a campaign reserve? Require explicit product limits and report the opportunity cost before choosing defaults.
- How much protected feedback is safe for each product? Begin with coarse outcomes and a finite query allowance. Require review when the protected pool is exhausted.
- What evidence would justify adoption? Compare independently confirmed improvements, regressions missed, false rejections and compute cost against a fixed suite. Higher scores on the new metric alone are insufficient.

**2026-12-22** — Proposed for discussion. No implementation, rollout or automatic acceptance authority has been approved by this document.
