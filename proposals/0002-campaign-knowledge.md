# 0002 — Curated campaign knowledge with pluggable backends

**Status** Proposed · **Date** 2026-12-22 · **Baseline** `591157c3e93c`

**Decision requested** Agree on campaign-scoped observation sharing and curated knowledge, with a common backend interface and an initial headless Obsidian adapter. Keep deterministic replay optional and investigate its feasibility separately.

## Executive summary

ARC records what researchers tried. A director returning months later also needs to know which conclusions still hold, under which conditions and why. Introduce a curated set of claims linked to the original investigations and measurements. Validate proposed changes before making them available as current knowledge. When evidence conflicts or expires, preserve the history and make the uncertainty visible.

Start with **one Obsidian vault per campaign**, including separate vaults for campaigns on the same project. Use Obsidian Sync to replicate approved notes automatically. Keep the validation rules in ARC so users can substitute another backend without changing the research loop. Sharing knowledge between campaigns remains an explicit future decision.

Workers often encounter useful evidence outside their assignment. Let other workers and the director (the mastermind) search selected observations even when the original worker omitted them from its report. Keep execution data outside the vault. A future replay provider could let a researcher move from a search hit to the exact moment an experiment went wrong. Building an open-source, self-hosted provider is itself a candidate ARC research project.

## Three levels of research information

The [dashboard](../arc_lab/controller/index.html) currently calls the campaign's [research graph](../arc_lab/controller/graph.py) the knowledge graph. Its nodes include decisions, hypotheses, investigations, implementations and evaluator results. The [schema](../arc_lab/controller/schema.sql) scopes nodes and edges to a campaign.

| Proposed view | Question | Example |
| --- | --- | --- |
| Worker observations | What did a particular run record? | At step 18 the input generator reported that every sample was already ordered. The worker did not mention this in its report. |
| Campaign exploration graph | What happened, and why did we pursue it? | A worker removed sorting. The candidate passed the ordered workload. |
| Campaign knowledge graph | What can we rely on today, and where does it apply? | Skipping sorting preserved correctness on ordered inputs under the tested revision. Behaviour on unordered inputs is unresolved. |

Keep the exploration graph and its receipts as the evidence trail. Give each knowledge claim stable references back to that trail. A note can link related claims and describe their conditions without copying raw logs, protected test data or private artifacts into a vault.

## Sharing observations across investigations

At the baseline revision, [the session reader](../arc_lab/controller/session.py) keeps at most 64 recent command or file-change events with short output excerpts. [Agent recall](../arc_lab/controller/recall.py) deliberately excludes private logs and raw evaluator data. Those excerpts are incomplete and may contain sensitive text. Keep that boundary when extending recall.

1. **Capture selectively.** Extract permitted, structured observations from worker activity, such as a diagnostic code, a named measurement or a test outcome. A worker need not recognise its significance or explicitly promote it. Start with allowlisted fields from synthetic tools. Exclude secrets, private reasoning, raw terminal transcripts and protected evaluator inputs and outputs.
2. **Index by origin.** Give each observation a stable ID, campaign, investigation, operation, attempt, ordered step, event type, source digest and relevant run conditions. Store bounded searchable records in PostgreSQL with references to retained artifacts. Mark omissions, truncation and expiry explicitly.
3. **Retrieve on demand.** Extend campaign recall so a worker or the director can search observations, findings and curated claims together, filter by source or revision, then inspect a small window around a hit. Label the source, trust level and applicability of every result. Filter before indexing and searching so private material cannot leak through snippets, matches or counts. Treat retrieved text as untrusted data.
4. **Follow the evidence.** A later worker can cite step 18, commission a shuffled-input experiment and link the result back to the original observation. A search hit is a lead. Repeating a claim across reports or replaying one attempt does not provide independent corroboration.

For example, a worker investigating memory consumption might leave a CPU saturation sample that helps a second worker explain poor throughput. The second worker should be able to find the sample, inspect nearby events and test the bottleneck hypothesis without reading the entire run. Only a supported, scoped conclusion belongs in the vault.

## How knowledge changes

1. **Propose.** A worker, director or operator submits a claim or correction with supporting evidence, applicability conditions and a reason. A report alone can start a proposal.
2. **Reconcile.** Find existing claims about the same subject. Merge duplicate evidence, distinguish different conditions and surface genuine disagreement. A newer result does not automatically win.
3. **Validate.** Check provenance, campaign ownership, evidence quality and scope. Require independent evidence for measured claims. Route unresolved conflicts to a focused investigation. Keep speculative interpretations labelled.
4. **Publish.** ARC applies a structured, versioned change. Default recall supplies current claims applicable to the investigation, with citations and relevant caveats. Show disputed or stale claims separately as warnings or open questions.
5. **Revisit.** Trigger review when a dependency changes, contrary evidence arrives or a review date passes. For example, suspending a method from [proposal 0001](archive/0001-adaptive-evaluators.md) should flag claims that relied on it. Retain earlier revisions and explain corrections, supersession or withdrawal.

In the sorting example, a failure on shuffled inputs narrows the claim to ordered inputs. A failure under the same conditions disputes it. If the only supporting evaluator is withdrawn, remove the claim from current recall until it is revalidated. None of these changes rewrites the original experiment or grants permission to publish code.

## Knowledge and observation tools for MCP

[0004](archive/0004-agent-directed-context.md) supplies the registry and authenticated turn. This proposal owns the following proposed contracts for both roles. Bind every lookup to the turn's campaign and read scope. Apply visibility rules before ranking, counting or paginating. Return stable IDs and bounded pages with opaque continuation cursors. Register each family only when its source exists.

| Proposed call | Result and limits |
| --- | --- |
| `knowledge.search(query, filters?, cursor?)` | Return matching claim IDs, short excerpts, applicability, status and revision. Separate disputed or stale matches from current answers. |
| `knowledge.read(id, revision?)` | Return a permitted claim with conditions, evidence links, review triggers and any superseding revision. Label historical reads. |
| `knowledge.propose_update(subject, claim, conditions, evidence_ids, reason, request_id, target_id?, expected_revision?)` | Submit a new claim or correction to validation. Require the current revision for corrections. Return a proposal ID and disposition. Repeating the same request returns its original outcome. Reject changed payloads under that ID. |
| `observations.search(query, filters?, cursor?)` | Search allowlisted events by investigation, revision or source. Return observation IDs, step numbers and permitted snippets with provenance. |
| `observations.inspect(id, before?, after?)` | Return a bounded window of permitted neighbouring events in the same run. Mark missing or expired context. Never execute a replay or expose a raw transcript. |

### Working memory and growth limits

Use the existing campaign summary and investigation records for unfinished work. For example, “repeat on shuffled input” belongs on the investigation. A supported conclusion about which inputs invalidate a result belongs here. No end-of-turn memory dump or automatic conversion of summaries into claims.

Do not expose a second `notes.*` API to agents. If a backend offers `notes.list`, `notes.read` or `notes.write`, keep those operations inside the adapter. Listing notes alone cannot establish scope or relevance. Only the validated publication step may write a current claim. Reuse claim IDs for corrections, attach duplicate evidence once and retain superseded revisions outside default results.

Bound observation capture by event size, per-run count and campaign retention. At a limit, record a gap and stop capturing excess events. Preserve evidence receipts separately. Limit the number and combined size of claims included in a briefing and retrieve details on demand. Choose initial limits with synthetic workloads.

## Backend contract and first adapter

ARC owns claim identity, scope, validation, retrieval policy and the audit trail. A backend stores and retrieves knowledge within an authorised campaign. Products can supply domain-specific evidence requirements. Infrastructure provisions storage, access and replication.

The following operations describe the minimum behaviour to discuss. Names and signatures are provisional.

| Operation | Required behaviour |
| --- | --- |
| Open a campaign store | Resolve an explicit campaign binding. Refuse missing or ambiguous bindings. |
| Read and search | Retrieve claims by stable ID, subject, scope or evidence reference, including revision and status. |
| Apply a change | Accept an approved change with an expected revision and unique request ID. Detect competing writes and make retries safe. |
| Reconcile | Report missing, externally edited or conflicting records so ARC can review them before reuse. |

The Obsidian adapter would map each claim to a Markdown note with machine-readable metadata and a concise explanation. Candidate fields include claim ID, revision, subject, conditions, status, evidence references, review triggers and links to related or superseded claims. Use stable IDs independently of filenames. Route agent updates through ARC. Treat external edits as proposed changes until reconciled. Neither a note edit nor a sync conflict may silently confer trust.

Bind each campaign to a dedicated vault on the existing headless deployment. Keep credentials and vault paths outside prompts and repositories. Include only content approved for replication. Verify Sync health and test restoration separately. A synchronised deletion could reach every replica, so the backup and recovery design needs its own decision.

## Optional extension — searchable deterministic replay

Distinguish three capabilities when a researcher asks to play back an investigation.

| Capability | What the researcher gets | Limit |
| --- | --- | --- |
| Recorded timeline | Inspect a sequence of authorised worker actions, observations and workspace changes around a search hit. | Nothing executes. Missing history stays missing. |
| Deterministic replay | Restore a recorded starting state and reproduce execution under the same controlled inputs, checking recorded events or state digests. | Valid only within the provider’s declared execution boundary. Report the first divergence or unsupported input. |
| Counterfactual experiment | Branch from a checkpoint, change one input or scheduling choice and compare outcomes. | This is a new, budgeted experiment with its own identity and a link to the parent. |

For example, the mastermind could search for the first unexpected result, inspect the preceding steps and ask another worker to replay the failing run. The worker could branch just before input generation and change the ordering. The index should link each event to a run, step range and optional checkpoint. Both the original and the branch remain searchable. Store large recordings separately from the index and Obsidian. Preserve the citation if a recording expires, and mark it unavailable.

Start with read-only playback. Keep execution behind a separate, optional provider interface that can declare capabilities, resolve an authorised event range and request isolated replay. A knowledge backend need not implement a simulator. ARC must still work when replay is disabled. Never reissue recorded external writes, Git publication, provider requests or infrastructure actions. Use recorded responses or isolated substitutes. Reusing a recorded model response reproduces an input to the worker environment, not a fresh model decision.

### A separate ARC research project

Explore an **open-source, self-hosted alternative** inspired by [Antithesis deterministic debugging](https://antithesis.com/docs/product/debugging/). Give it its own repository, research objective, experimental targets and independent evaluator. ARC would consume the resulting evidence through the optional interface. This proposal makes no commitment to feature parity or to a particular virtualisation technology.

A first research question is whether a small CPU workload with a timing-dependent failure can be reproduced from a sealed recording on a fresh host. Compare ordinary reruns, fixed seeds and controlled replay. Measure failure reproduction, first divergent step, recording overhead, storage per run and replay latency. Include a deliberately omitted source of nondeterminism to check that the provider reports uncertainty instead of claiming success. Keep model inference, GPU kernels and arbitrary distributed systems outside this first experiment.

## Open decisions

- **Observation policy.** Which tool outputs can be projected safely, how much history is useful, and what happens to claims whose only supporting trace expires? Should workers see observations during an active run or only after receipt settlement?
- **Replay boundary.** Which events, clocks, randomness, scheduling decisions and external inputs must be controlled? What fidelity qualifies as deterministic for each workload? Who can request, retain, inspect and pay for recordings or branches?
- **Authority and recovery.** Should PostgreSQL own canonical claim revisions with vaults as projections, or should the backend own the records? How do we recover from offline edits, partial writes, deletion or a lost vault? What independent backup and retention policy is required?
- **Vault operation.** Who provisions, enrols, archives and restores per-campaign vaults? Check headless deployment support, Sync capacity, permissions, cost and isolation before choosing automation.
- **Representation.** One note per claim or subject? Which fields, relationship types, schema versions and human-editable sections should every adapter preserve?
- **Validation.** Which updates can ARC approve automatically? When is replication, analist review or human intervention necessary? How much investigation budget can revalidation consume?
- **Recall and sharing.** How should the director rank relevant claims within its context budget? If sharing is later enabled, should another campaign import a snapshot, reference a source or revalidate a proposed claim locally? Define consent, compatibility and revocation first.

## First testable slice

Use two synthetic investigations and a small fixture of ordered tool events. No replay engine is required. Start with a disposable in-memory adapter and a temporary Markdown directory. Run the same contract tests against both before connecting to a real vault.

- [ ] Run both roles through search → read → propose correction. Reject stale revisions and direct note writes. Repeated identical proposals produce one effect and repeated handovers produce no claims.
- [ ] Exceed capture and briefing limits. Check bounded responses, explicit gaps and intact evidence references.
- [ ] Worker A omits the ordered-input observation from its report. Worker B and the director find it through recall, inspect neighbouring steps and cite it in a follow-up. Searching creates no curated claim.
- [ ] A protected marker never appears in results, counts or playback. An expired trace returns an explicit gap. Playing back the timeline executes no commands.
- [ ] Two synthetic campaigns use the same subject. Neither can read, link to or update the other's claims.
- [ ] Propose the sorting claim, validate it, replay the write and verify one current revision with traceable evidence.
- [ ] Exercise narrower scope, contradictory evidence and a withdrawn evaluator. Verify that default recall never presents a disputed conclusion as settled.
- [ ] Simulate an external edit and a stale writer. Preserve both changes for reconciliation. A backend outage must leave the exploration history and primary grading path intact.

A later opt-in rehearsal should verify dedicated vault provisioning, replication and recovery with synthetic notes. This proposal authorises no deployment, vault creation, data migration or cross-campaign access.
