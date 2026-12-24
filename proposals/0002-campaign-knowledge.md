# 0002 — Curated campaign knowledge with pluggable backends

**Status** Proposed · **Date** 2026-12-22 · **Original baseline** `591157c3e93c` · **Reviewed against** `cb0fab9`

**Decision requested** Agree on campaign-scoped observation sharing and curated knowledge, with a common backend interface and an initial headless Obsidian adapter. Include a read-only searchable timeline and challenge tools for workers and the analist. Track executable replay separately in [0009](0009-deterministic-replay.md).

## Executive summary

ARC records what researchers tried. A director returning months later also needs to know which conclusions still hold, under which conditions and why. Introduce a curated set of claims linked to the original investigations and measurements. Validate proposed changes before making them available as current knowledge. When evidence conflicts or expires, preserve the history and make the uncertainty visible.

Start with **one Obsidian vault per campaign**, including separate vaults for campaigns on the same project. Use Obsidian Sync to replicate approved notes automatically. Keep the validation rules in ARC so users can substitute another backend without changing the research loop. Sharing knowledge between campaigns remains an explicit future decision.

Workers often encounter useful evidence outside their assignment. Let other workers and the director (the mastermind) search selected observations even when the original worker omitted them from its report. Keep execution data outside the vault. A future replay provider could let a researcher move from a search hit to the exact moment an experiment went wrong. Building an open-source, self-hosted provider is itself a candidate ARC research project.

## Three levels of research information

At the original baseline the [dashboard](https://github.com/scrungus-homelab/arc/blob/591157c3e93c/arc_lab/controller/index.html) called the campaign's [research graph](../arc_lab/controller/graph.py) the knowledge graph. Its nodes include decisions, hypotheses, investigations, implementations and evaluator results. The [schema](../arc_lab/controller/schema.sql) scopes nodes and edges to a campaign.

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
4. **Follow the evidence.** A later worker can cite step 18, request a shuffled-input experiment and link the result back to the original observation. A search hit is a lead. Repeating a claim across reports or replaying one attempt does not provide independent corroboration.

For example, a worker investigating memory consumption might leave a CPU saturation sample that helps a second worker explain poor throughput. The second worker should be able to find the sample, inspect nearby events and test the bottleneck hypothesis without reading the entire run. Only a validated, scoped conclusion belongs in the vault as current knowledge.

## Decision record — who decides what to trust

**Agreed governance (option B).** All AI judgement belongs to agents. The controller runs deterministic queries and policy checks. It never starts a hidden Codex review, calls a model, generates embeddings or interprets prose. An analist review is an explicit, budgeted agent turn. The analist approves the classification, interprets the evidence and decides whether to endorse a claim. ARC enforces minimum requirements that the analist may strengthen. No second vote is required for knowledge. [0001](archive/0001-adaptive-evaluators.md) retains its separate rules for evaluator changes.

Workers, the mastermind and the analist can propose classifications, cite evidence and challenge revisions. Operators can submit attributed corrections. The mastermind prioritises spending. The analist can commission bounded replication or falsification work within the existing methodology allowance. Workers execute those investigations. If no allowance remains, keep the review pending. Recording a challenge or plan never reserves compute by itself.

### Claim type and evidence status

Keep **what the claim says** separate from **how it may be used**. Store the type, structured scope, supporting and contrary sources, evidence status, review flags and immutable revision. A hypothesis with several supporting observations is still a hypothesis. A negative result can be a statement about one attempt or a broader finding. Record that distinction explicitly.

The following retrieval defaults and numerical limits are proposed for the synthetic trial. Apply permission and applicability filters first. Return separate groups for current findings, leads and warnings. Historical reads require an explicit request. Status controls eligibility before relevance ranking.

| Status | Meaning | Retrieval and permitted use |
| --- | --- | --- |
| Proposed | An attributed submission awaiting evidence or review | Available to the review queue and explicit searches. Use to frame a question. |
| Supported | At least one qualifying source | Searchable as a lead. Cite the source when planning a follow-up. |
| Corroborated | At least two sources meeting the configured independence rule | Prioritise for review. May guide experiment selection, but stays outside established answers pending endorsement. |
| Validated | Analist endorsement and all applicable checks passed | Eligible for default answers and briefings within the recorded scope. Cite the exact revision when relying on it. |
| Disputed | A verified conflict or an explicit analist dispute remains unresolved | Warn affected agents and show both sides. Withhold from established answers. |
| Stale | Required support or validity has lapsed | Show a warning where relevant and suggest revalidation. Preserve the historical result. |
| Withdrawn | An explicit withdrawal with a reason | Historical reads and citation resolution only. Return the reason and any replacement. |

These are not mandatory sequential steps. One receipt can support validation of a single-run result. Store source counts and endorsement separately so a validated claim can show how much evidence it has. A review flag alone does not displace a valid finding. Dispute, staleness or withdrawal overrides any earlier endorsement. Superseded revisions remain historical. A valid finding outside its scope is simply inapplicable to that query.

Default worker briefings include relevant validated findings and warnings. The mastermind may request a separate list of promising leads. The analist's review queue includes proposed, supported, corroborated, disputed and stale records. Hypotheses, theories, heuristics and open questions remain labelled research leads even after review. Promote a tested conclusion through a linked finding with its own scope and checks. An authenticated human assertion establishes attribution. Only an approved specification or policy can impose a binding constraint.

ARC can enforce these distinctions in search results, automatic context, structured citations and validation requests. It cannot police what an agent infers from prose. An agent may use a disputed result to design a test. ARC must reject it as a current supporting premise in a structured validation request. No status can change a primary grade, grant permissions or authorise a merge.

### Minimum evidence requirements

**Agreed boundary.** ARC enforces evidence integrity, provenance and the distinction between a recorded result and a generalised finding. A single-run receipt alone cannot establish general applicability. ARC sets no universal experiment count, statistical threshold or required axis of variation. The approved project policy and the analist’s plan specify those scientific requirements. Without an applicable rule for generalisation, keep the result scoped to its run and request a plan.

“Fixed” means versioned rules that an agent cannot waive during a review. Combine the ARC baseline, approved project requirements and the analist's committed plan. Require every applicable rule. Take the largest minimum count and the union of required controls. Block incompatible rules, missing required metadata and unknown policy versions. Return the unmet checks so the agent knows what would close the gap. A stricter project policy may require more evidence for a particular metric or workload. For example, if the project requires five runs and the analist requests eight, the controller requires eight. Neither an agent nor a vault edit can lower the project minimum to three.

For every validation, check the authenticated role, campaign, exact claim revision, approved policy version, evidence provenance, declared scope and current eligibility. Require the analist's recorded decision and rationale. The controller resolves evidence IDs itself. Agent-supplied counts, status labels and assertions of independence carry no authority. Passing the checks makes endorsement possible. It never produces an endorsement automatically.

| Proposed class | Example minimum for the first trial |
| --- | --- |
| Observation | One attributable, settled event with source and step. This establishes what was recorded. |
| Architectural fact | A resolvable source reference at the named revision and path. The analist checks the interpretation. |
| Documented constraint | A reference to the applicable approved specification and version. |
| Single-run experimental result, positive or negative | One eligible independent evaluator receipt matching the implementation, metric, workload and attempt. Restrict the finding to that run. |
| Generalised experimental finding, positive or negative | Require an explicit independence rule, qualifying evidence across the declared scope and all required controls. For the synthetic trial only, use two distinct original executions with different input orders. |
| Hypothesis, theory, heuristic or open question | Record rationale and a test or supporting references as appropriate. No replication is required to retain a lead. It cannot satisfy a factual evidence requirement. |
| Human assertion | An authenticated author and revision. Apply the corresponding factual or experimental rules before treating its contents as established. |

The two-execution example belongs to the synthetic project policy. It cannot establish statistical significance or prove a universal claim. An agent proposes a type and scope. The analist checks whether the prose overstates them. ARC can reject a request for general applicability backed only by a single-run record. It cannot detect a sweeping sentence disguised as a narrow finding. Retain the classification decision, show the machine-checked scope alongside the prose and permit challenges.

### Independence and validation plans

Trace each citation to its original evidence. Multiple reports, copied artifacts, retries of a write and deterministic replays of one attempt count once. A fresh run on identical inputs tests repeatability. Distinct seeds may test sampling variation. Distinct dataset, evaluator and environment digests demonstrate variation along those respective dimensions. None substitutes for a different required dimension. Count only controller-verifiable metadata. The analist judges whether the design supports the conclusion.

For example, a receipt showing a 30% gain in run 184 can validate a statement about that run. To claim a gain across datasets, a project might require two datasets. The analist could commit this stricter plan before commissioning additional experiments.

```json
{
  "claim_id": 42,
  "expected_revision": 3,
  "minimum_executions": 3,
  "minimum_distinct_seeds": 3,
  "minimum_distinct_datasets": 2,
  "required_controls": ["ordered", "shuffled"],
  "rationale": "Check whether the gain persists across datasets and input order."
}
```

Count distinct values across eligible receipts in this example. If every dataset must cover both controls, encode that additional coverage rule explicitly. Three runs on one dataset fail the dataset check. Three runs on two datasets with all controls may still show a slowdown. The analist must examine the outcomes, including contrary results, before endorsing anything.

Bind each plan to a claim revision, policy version, metric, comparison and required conditions. Distinguish existing exploratory evidence from new confirmation runs. Freeze the plan before collecting its confirmation runs. Retain every amendment, reason and prior outcome. A replacement plan cannot retroactively label observed runs as precommitted confirmation. Recheck current policy at publication and flag dependent findings for review when the policy changes.

## How knowledge changes

1. **Propose.** A worker, analist, mastermind or operator submits a claim or correction with supporting evidence, applicability conditions and a reason. A report alone can start a proposal.
2. **Reconcile.** Find existing claims about the same subject. Merge duplicate evidence, distinguish different conditions and surface genuine disagreement. A newer result does not automatically win.
3. **Validate.** Check provenance, campaign ownership, evidence quality and scope. Apply the evidence rules for the declared type and scope. Route unresolved conflicts to a focused investigation. Keep speculative interpretations labelled.
4. **Publish.** ARC applies a structured, versioned change. Default recall supplies current claims applicable to the investigation, with citations and relevant caveats. Show disputed or stale claims separately as warnings or open questions.
5. **Revisit.** Trigger review when a dependency changes, contrary evidence arrives or a review date passes. For example, suspending a method from [proposal 0001](archive/0001-adaptive-evaluators.md) should flag claims that relied on it. Retain earlier revisions and explain corrections, supersession or withdrawal.

In the sorting example, a failure on shuffled inputs narrows the claim to ordered inputs. A failure under the same conditions disputes it. If the only supporting evaluator is withdrawn, withhold the claim from current answers until it is revalidated. None of these changes rewrites the original experiment or grants permission to publish code.

### Reconciliation and validation in practice

Use the following proposed workflow for review. Use a campaign-local subject ID, a testable assertion, structured conditions and links to the original evidence. For example, a worker proposes that implementation 57 preserves lookup correctness for **all** input orders at revision R. The receipt only covers ordered inputs.

1. **Find related claims.** At successful turn settlement the controller resolves evidence references and checks the expected revision. Match structured subject, property, component path, implementation, investigation, evidence and evaluator IDs. Follow explicit claim links and bounded dependency edges. Use PostgreSQL full-text search for overlapping terms. Return candidates with match reasons. Deduplicate exact references automatically. The analist decides whether claims duplicate, support, refine or contradict each other, apply under different conditions, are unrelated or need further investigation. Keep each distinct source once. Similar prose is a reason to compare two claims, never a reason to overwrite one.
2. **Compare scope.** Compare revision, workload, input class, metric and environment where relevant. A result on shuffled inputs conflicts with an all-orders guarantee. It can coexist with a guarantee limited to ordered inputs. Unknown fields mean uncertain applicability. For noisy performance measurements compare the declared metric, tolerance and replication rule before calling a difference a contradiction. The analist resolves ambiguous comparisons.
3. **Check evidence.** The controller verifies each receipt, its campaign, the candidate and method versions, the measured conditions and the current eligibility of the method. Multiple reports citing one attempt count once. A report or incidental observation can open a question. A measured claim needs an independent check appropriate to its scope. A passing sample alone cannot establish a universal guarantee.
4. **Decide.** The analist can endorse a claim, propose a narrower revision, request replication or falsification, dispute, defer or reject it. Require the rationale and citations. An author cannot supply their own independent check. For example, request a shuffled run against the retained implementation. If it fails, reject the generalisation and preserve any separately supported ordered-input finding. If the allowance is exhausted, leave the request pending and show the gap to the mastermind.
5. **Commit once.** In one transaction recheck evidence eligibility and expected revisions, append the decision and update the current revision and dependency links. If the evidence or claim changed during review, return it for reconciliation. Do not publish a stale decision. No knowledge decision changes a grade, a campaign limit or the authority to merge.

### Challenges and revisits

Workers and the analist can challenge claims, including validated ones. The mastermind and authenticated operators have the same ability. A challenge names the exact revision, explains the suspected problem and optionally cites contrary evidence or suggests a falsifying test. Show the challenger the review ID and disposition. Coalesce duplicate challenges against the same revision. A challenge alone adds a visible review flag. It cannot silently withdraw a claim or spend resources. An analist challenging a claim must meet the same evidence requirements as a worker.

| Trigger | Controller response |
| --- | --- |
| A settled measurement contradicts the same assertion under matching conditions | Mark the claim disputed when a configured comparison establishes the conflict. Otherwise queue comparison by the analist. |
| A method is suspended, a receipt is invalidated or a supporting claim is withdrawn | Recheck dependent claims. Immediately withhold those that lose required support. Retain independently sufficient evidence and record what changed. |
| A campaign revision, dependency or workload changes | Check only claims that declared that dependency. Keep the old result valid for its original scope and withhold it from incompatible briefings. |
| A review date arrives or an authorised participant challenges a claim | Open or update a review with the reason. A review date alone does not falsify a finding. |
| An observation expires | Mark a gap. Retain a claim backed by independent receipts. Reassess it if required evidence is no longer verifiable. |

Index dependencies by campaign, object and version. Process these events at settlement or configuration change, and check due dates on the next controller tick. Recheck critical eligibility on read so a delayed queue cannot present withdrawn evidence as current. Deduplicate review work by claim revision, bound dependency traversal and remember visited IDs. Queue affected dependants for continued processing. The analist prioritises reviews under the approved allowance. The mastermind sees unresolved risks and can reprioritise work.

### Selecting the initial briefing

Extend the controller's [existing context builder](https://github.com/scrungus-homelab/arc/blob/cb0fab9/arc_lab/controller/graph.py). The controller can select a small set deterministically without an extra model call.

1. Use the current objective, investigation title, linked implementation, declared paths, method and revision as available. For a mastermind turn use the active research frontier. For an analist turn use the challenged claim and its dependencies.
2. Filter by campaign and visibility before ranking. Exclude incompatible conditions. Unknown applicability may appear as a labelled caveat. Only validated, applicable findings go into current knowledge.
3. Prioritise direct warnings and constraints, then claims linked to the target or its dependencies, then matching subjects and text. Break ties by evidence quality, last validation and stable ID. Deduplicate by claim and prefer distinct subjects.
4. Start the synthetic trial with at most five excerpts and 2 KiB total, reserving space for a relevant warning. Show the claim ID, revision, applicability, reason for inclusion and citation. If relevant warnings overflow, include a continuation link. Never rely on briefing text to enforce mandatory policy.
5. Log selected IDs, revisions and match reasons with the turn. Measure whether agents find relevant older claims, how often irrelevant material appears and how much context is consumed. Allow MCP retrieval beyond the initial selection.

For a worker removing a sort, a linked warning about a benchmark covering only ordered inputs should outrank a recent but unrelated memory optimisation. A worker profiling memory might receive neither sorting claim.

## Knowledge and observation tools for MCP

[0004](archive/0004-agent-directed-context.md) supplies the registry and authenticated turn. This proposal owns the following proposed contracts for workers, the mastermind and the analist. Bind every lookup to the turn's campaign and read scope. Apply visibility rules before ranking, counting or paginating. Return stable IDs and bounded pages with opaque continuation cursors. Register each family only when its source exists. Restrict the two validation tools to the analist. Bind all writes to successful turn settlement and reject changed payloads under an existing request ID.

| Proposed call | Result and limits |
| --- | --- |
| `knowledge.search(query, filters?, cursor?)` | Filter by type, status and scope. Group current answers, leads and warnings separately. Return IDs, excerpts, applicability, match reasons, status and revision. |
| `knowledge.read(id, revision?)` | Return type, scope, evidence links, independence checks, plan, unmet requirements, review triggers and any superseding revision. Label historical reads. |
| `knowledge.propose_update(subject, claim, type, scope, conditions, evidence_ids, reason, request_id, target_id?, expected_revision?)` | Submit a new claim or correction to validation. Require the current revision for corrections. Return a proposal ID and disposition. Repeating the same request returns its original outcome. Reject changed payloads under that ID. |
| `knowledge.challenge(id, expected_revision, reason, request_id, evidence_ids?, suggested_test?)` | Open a review on a specific claim revision. Bind identity to the authenticated turn. Apply the same settlement, scope and retry checks as proposals. |
| `knowledge.plan_validation(id, expected_revision, rules, reason, request_id)` | Analist only. Commit a versioned plan satisfying the baseline and project policy. Return the effective requirements. |
| `knowledge.review(id, expected_revision, decision, evidence_ids, reason, request_id, plan_revision?)` | Analist only. Record the decision at settlement. Reject stale plans and return unmet checks on attempted endorsement. |
| `observations.search(query, filters?, cursor?)` | Search allowlisted events by investigation, revision or source. Return observation IDs, step numbers and permitted snippets with provenance. |
| `observations.inspect(id, before?, after?)` | Return a bounded window of permitted neighbouring events in the same run. Mark missing or expired context. Never execute a replay or expose a raw transcript. |

### Working memory and growth limits

Use the existing campaign summary and investigation records for unfinished work. For example, “repeat on shuffled input” belongs on the investigation. A validated conclusion about which inputs invalidate a result belongs here. No end-of-turn memory dump or automatic conversion of summaries into claims.

Do not expose a second `notes.*` API to agents. If a backend offers `notes.list`, `notes.read` or `notes.write`, keep those operations inside the adapter. Listing notes alone cannot establish scope or relevance. Only the validated publication step may write a current claim. Reuse claim IDs for corrections, attach duplicate evidence once and retain superseded revisions outside default results.

Bound observation capture by event size, per-run count and campaign retention. At a limit, record a gap and stop capturing excess events. Preserve evidence receipts separately. Limit the number and combined size of claims included in a briefing and retrieve details on demand. Choose initial limits with synthetic workloads.

## Backend contract and first adapter

ARC owns claim identity, scope, validation, retrieval policy and the audit trail. A backend stores and retrieves knowledge within an authorised campaign. Products can supply domain-specific evidence requirements. Infrastructure provisions storage, access and replication.

External notes cannot set evidence status, change the validation policy or override a challenge. The following operations describe the minimum behaviour to discuss. Names and signatures are provisional.

| Operation | Required behaviour |
| --- | --- |
| Open a campaign store | Resolve an explicit campaign binding. Refuse missing or ambiguous bindings. |
| Read and search | Retrieve claims by stable ID, subject, scope or evidence reference, including revision and status. |
| Apply a change | Accept an approved change with an expected revision and unique request ID. Detect competing writes and make retries safe. |
| Reconcile | Report missing, externally edited or conflicting records so ARC can review them before reuse. |

The Obsidian adapter would map each claim to a Markdown note with machine-readable metadata and a concise explanation. Candidate fields include claim ID, revision, subject, conditions, status, evidence references, review triggers and links to related or superseded claims. Use stable IDs independently of filenames. Route agent updates through ARC. Treat external edits as proposed changes until reconciled. Neither a note edit nor a sync conflict may silently confer trust.

Bind each campaign to a dedicated vault on the existing headless deployment. Keep credentials and vault paths outside prompts and repositories. Include only content approved for replication. Verify Sync health and test restoration separately. A synchronised deletion could reach every replica, so the backup and recovery design needs its own decision.

## Searchable timeline

The first timeline is read-only. Search and inspect bounded, permitted events from a settled attempt. In [the current reader](https://github.com/scrungus-homelab/arc/blob/cb0fab9/arc_lab/controller/session.py), the activity buffer holds 64 recent command or file-change events and at most 512 characters of output per excerpt. It cannot recover an omitted measurement or a dropped event. Never index those raw excerpts as shared knowledge.

Start with controller-owned events and one instrumented synthetic tool. For example, emit a typed input-order observation when the generator runs, even if the worker omits it from the report. Project only approved fields at source, before truncation. A worker-produced event remains an unverified lead. Bind it to the attempt, source and sequence through the settled receipt. Use a separate bounded record stream. A retry must not duplicate events.

Assign public ordering within the permitted stream so hidden events cannot be counted through gaps. Report permitted data lost to truncation or expiry. Preserve the original citation when a window is unavailable. Historical runs without structured capture must say so. No live streaming, execution or automatic reissue of commands is required.

[0009](0009-deterministic-replay.md) covers executable replay and counterfactual experiments separately. The timeline works without a replay provider.

## Open decisions

- **Observation policy.** Which tool outputs can be projected safely and how much history is useful? Should later versions extend settled observations to live sharing under 0003?
- **Authority and recovery.** Should PostgreSQL own canonical claim revisions with vaults as projections, or should the backend own the records? How do we recover from offline edits, partial writes, deletion or a lost vault? What independent backup and retention policy is required?
- **Vault operation.** Who provisions, enrols, archives and restores per-campaign vaults? Check headless deployment support, Sync capacity, permissions, cost and isolation before choosing automation.
- **Representation.** One note per claim or subject? Which fields, relationship types, schema versions and human-editable sections should every adapter preserve?
- **Validation.** Which exact minimum counts and independence dimensions should the synthetic trial and each approved project require? How much of the methodology allowance should be reserved for revalidation?
- **Recall and sharing.** How should the director rank relevant claims within its context budget? If sharing is later enabled, should another campaign import a snapshot, reference a source or revalidate a proposed claim locally? Define consent, compatibility and revocation first.

## First testable slice

Use two synthetic investigations and a small fixture of ordered tool events. No replay engine is required. Start with a disposable in-memory adapter and a temporary Markdown directory. Run the same contract tests against both before connecting to a real vault.

- [ ] Run workers, the mastermind and the analist through search → read → propose correction. Reject stale revisions and direct note writes. Repeated identical proposals produce one effect and repeated handovers produce no claims.
- [ ] Validate a single-run result with one receipt. Refuse a generalisation backed by that receipt, two reports and a replay. Reject missing dataset coverage, a weaker plan and a stale endorsement. Verify that eligible evidence still needs an analist decision.
- [ ] Query the same subject as a worker, mastermind and analist. Verify separation of current answers, leads, warnings and history. Reject disputed premises while allowing citations for challenge or investigation.
- [ ] Repeat candidate retrieval with fixed inputs and no inference provider. Verify stable ordering and match reasons. Confirm that a text match never merges claims or triggers an unbudgeted agent turn.
- [ ] Submit worker and analist challenges, retry them and change the claim mid-review. Verify one pending review, preserved reasons, no automatic spend and no stale decision.
- [ ] Rank an old directly applicable warning above recent unrelated claims. Repeat with a different investigation and verify the warning disappears. Suspend the sole supporting method between selection and a new read.
- [ ] Exceed capture and briefing limits. Check bounded responses, explicit gaps and intact evidence references.
- [ ] Worker A omits the ordered-input observation from its report. Worker B and the director find it through recall, inspect neighbouring steps and cite it in a follow-up. Searching creates no curated claim.
- [ ] A protected marker never appears in results, counts or playback. An expired trace returns an explicit gap. Playing back the timeline executes no commands.
- [ ] Two synthetic campaigns use the same subject. Neither can read, link to or update the other's claims.
- [ ] Propose the sorting claim, validate it, replay the write and verify one current revision with traceable evidence.
- [ ] Exercise narrower scope, contradictory evidence and a withdrawn evaluator. Verify that default recall never presents a disputed conclusion as settled.
- [ ] Simulate an external edit and a stale writer. Preserve both changes for reconciliation. A backend outage must leave the exploration history and primary grading path intact.

A later opt-in rehearsal should verify dedicated vault provisioning, replication and recovery with synthetic notes. This proposal authorises no deployment, vault creation, data migration or cross-campaign access.
