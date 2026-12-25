# 0011 — Deterministic execution replay and counterfactual experiments

**Status** Proposed · **Date** 2026-12-24 · **Baseline** [ARC cb0fab9](https://github.com/scrungus-homelab/arc/tree/cb0fab9)

**Decision requested** Choose whether to trial an optional, self-hosted replay provider on a sealed synthetic CPU workload. This proposal grants no approval to record campaigns or deploy infrastructure.

## Executive summary

A researcher can use the [0002 timeline](archive/0002-campaign-knowledge.md) to see that a test failed after a particular event. To understand a timing-dependent failure they may also need to reproduce the original execution, then change one scheduling choice. This proposal separates those operations and defines what ARC can infer from each.

| Operation | Result | Evidence |
| --- | --- | --- |
| Inspect a recorded timeline | A permitted sequence of historical events, including any gaps | A view of the original run |
| Replay a sealed execution | A comparison of the reproduced event sequence and state against the recording | A fidelity check on the same attempt |
| Branch from a checkpoint | A new run with one declared change and a link to its parent | A separate, budgeted experiment subject to normal evidence checks |

## Worked example

A synthetic two-worker counter occasionally loses an increment. Both workers read the old value before either writes. The timeline shows a final count of one when two were expected. Rerunning the test with the same random seed can still produce a different interleaving.

1. A researcher follows the observation to a recording for that attempt. The provider declares support for this cooperative CPU scheduler and the captured input sources.
2. ARC restores a fresh, isolated workspace. The provider supplies the recorded scheduling choices and checks each state digest. A matching execution reproduces the lost increment. A mismatch identifies the first divergent step.
3. A worker proposes branching before the second read. ARC reserves a new experiment within the campaign's allowance. The worker changes the scheduling choice so the first write finishes before the second read. The branch returns two.
4. The analist can cite the paired result as a lead and request independent tests of a fix. Replaying the original failure ten times still represents one original observation.

A second example could branch before input generation and shuffle an ordered workload. Preserve the original run and its citations in both cases.

## Provider and controller responsibilities

Keep the provider optional. A campaign can use ARC and its knowledge base with recording disabled. The provider advertises a versioned execution boundary, supported input sources, checkpoint format, fidelity checks and estimated cost. The controller owns campaign isolation, permission checks, budgets, attempt identity and evidence status.

- **Capture.** Before execution, declare which clocks, randomness, file reads, external responses and scheduling decisions are controlled. Record the starting image, source revision, workspace digest, environment description, input digests and provider version. Refuse unsupported sources or mark the recording incomplete. Never capture credentials or private reasoning.
- **Seal.** Store immutable recordings and checkpoints separately from the searchable observation index and any Markdown vault. Bind permitted event ranges to opaque references scoped to the originating campaign and attempt. Record retention, byte limits and omitted ranges.
- **Replay.** Resolve the authorised range, verify inputs, restore in isolation and compare ordered events and state digests. Return matched, diverged, unsupported or unavailable with the first affected step where known. Matching final output alone is insufficient. Stop at an uncontrolled input. Never repeat Git publication, provider requests, infrastructure actions or other external writes. Recorded model responses can only reproduce inputs supplied to the environment.
- **Branch.** Reserve a distinct operation before execution. Record the parent checkpoint, changed input, budget and new receipts. Route any candidate through the ordinary primary evaluator. No replay result grants acceptance or changes knowledge automatically.
- **Recover.** Deduplicate repeated requests and account for interrupted attempts. If execution is uncertain, block automatic reruns until reconciled. When a recording expires, preserve its citation and report unavailability. A provider outage must leave ordinary research and read-only timeline access usable.

## Research direction and trade-offs

Investigate an open-source, self-hosted provider inspired by [Antithesis deterministic debugging](https://antithesis.com/docs/product/debugging/). A separate ARC research project could own the provider repository, objective, experimental targets and independent evaluator. Begin with an explicit scheduler in a synthetic harness. Its results only establish fidelity inside that harness. Defer arbitrary native processes, model inference, GPU kernels and distributed systems.

Compare ordinary reruns, fixed seeds and controlled replay on a fresh host. Measure failure reproduction rate, first divergent step, recording overhead, bytes per run and replay latency. A lightweight rerun may suffice for a deterministic workload. Recording every input can impose substantial cost and introduce new sensitive data.

## Open decisions

- Which workload and event sources should the first provider guarantee? What state must match at each checkpoint?
- Which roles may enable recording, inspect it, request a replay or commission a branch? Which allowance pays for storage and execution?
- What limits, retention, deletion and restoration rules should apply? How should a researcher request a longer retention period for a cited attempt?
- When would the trial justify a separate research campaign or a more general provider?

## First testable slice

Use disposable fixtures and no live credentials or product data.

- [ ] Record the two-worker failure and replay it on a fresh host. Verify equal intermediate state digests and final output.
- [ ] Omit a scheduling choice, vary an input and corrupt a checkpoint. Require unsupported or divergent results at the appropriate step.
- [ ] Branch at the known scheduling choice. Verify a new identity, one charge, an unchanged parent and a different result. Reject a branch without budget.
- [ ] Deny cross-campaign reads and external effects. Verify that a missing recording leaves the timeline usable and that repeated replay never increases independent evidence counts.
