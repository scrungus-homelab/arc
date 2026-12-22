# 0002 — Curated campaign knowledge with pluggable backends

**Status** Proposed · **Date** 2026-12-22 · **Baseline** `591157c3e93c`

**Decision requested** Agree on a campaign-scoped knowledge layer, a common backend interface and a first adapter for the existing headless Obsidian deployment. Defer cross-campaign sharing and the exact storage format.

## Executive summary

ARC records what researchers tried. A director returning months later also needs to know which conclusions still hold, under which conditions and why. Introduce a curated set of claims linked to the original investigations and measurements. Validate proposed changes before making them available as current knowledge. When evidence conflicts or expires, preserve the history and make the uncertainty visible.

Start with **one Obsidian vault per campaign**, including separate vaults for campaigns on the same project. Use Obsidian Sync to replicate approved notes automatically. Keep the validation rules in ARC so users can substitute another backend without changing the research loop. Sharing knowledge between campaigns remains an explicit future decision.

## Two views of research

The [dashboard](../arc_lab/controller/index.html) currently calls the campaign's [research graph](../arc_lab/controller/graph.py) the knowledge graph. Its nodes include decisions, hypotheses, investigations, implementations and evaluator results. The [schema](../arc_lab/controller/schema.sql) scopes nodes and edges to a campaign.

| Proposed view | Question | Example |
| --- | --- | --- |
| Campaign exploration graph | What happened, and why did we pursue it? | A worker removed sorting. The candidate passed the ordered workload. |
| Campaign knowledge graph | What can we rely on today, and where does it apply? | Skipping sorting preserved correctness on ordered inputs under the tested revision. Behaviour on unordered inputs is unresolved. |

Keep the exploration graph and its receipts as the evidence trail. Give each knowledge claim stable references back to that trail. A note can link related claims and describe their conditions without copying raw logs, protected test data or private artifacts into a vault.

## How knowledge changes

1. **Propose.** A worker, director or operator submits a claim or correction with supporting evidence, applicability conditions and a reason. A report alone can start a proposal.
2. **Reconcile.** Find existing claims about the same subject. Merge duplicate evidence, distinguish different conditions and surface genuine disagreement. A newer result does not automatically win.
3. **Validate.** Check provenance, campaign ownership, evidence quality and scope. Require independent evidence for measured claims. Route unresolved conflicts to a focused investigation. Keep speculative interpretations labelled.
4. **Publish.** ARC applies a structured, versioned change. Default recall supplies current claims applicable to the investigation, with citations and relevant caveats. Show disputed or stale claims separately as warnings or open questions.
5. **Revisit.** Trigger review when a dependency changes, contrary evidence arrives or a review date passes. For example, suspending a method from [proposal 0001](0001-adaptive-evaluators.md) should flag claims that relied on it. Retain earlier revisions and explain corrections, supersession or withdrawal.

In the sorting example, a failure on shuffled inputs narrows the claim to ordered inputs. A failure under the same conditions disputes it. If the only supporting evaluator is withdrawn, remove the claim from current recall until it is revalidated. None of these changes rewrites the original experiment or grants permission to publish code.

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

## Open decisions

- **Authority and recovery.** Should PostgreSQL own canonical claim revisions with vaults as projections, or should the backend own the records? How do we recover from offline edits, partial writes, deletion or a lost vault? What independent backup and retention policy is required?
- **Vault operation.** Who provisions, enrols, archives and restores per-campaign vaults? Check headless deployment support, Sync capacity, permissions, cost and isolation before choosing automation.
- **Representation.** One note per claim or subject? Which fields, relationship types, schema versions and human-editable sections should every adapter preserve?
- **Validation.** Which updates can ARC approve automatically? When is replication, methodologist review or human intervention necessary? How much investigation budget can revalidation consume?
- **Recall and sharing.** How should the director rank relevant claims within its context budget? If sharing is later enabled, should another campaign import a snapshot, reference a source or revalidate a proposed claim locally? Define consent, compatibility and revocation first.

## First testable slice

Start with a disposable in-memory adapter and a temporary Markdown directory. Run the same contract tests against both before connecting to a real vault.

- [ ] Two synthetic campaigns use the same subject. Neither can read, link to or update the other's claims.
- [ ] Propose the sorting claim, validate it, replay the write and verify one current revision with traceable evidence.
- [ ] Exercise narrower scope, contradictory evidence and a withdrawn evaluator. Verify that default recall never presents a disputed conclusion as settled.
- [ ] Simulate an external edit and a stale writer. Preserve both changes for reconciliation. A backend outage must leave the exploration history and primary grading path intact.

A later opt-in rehearsal should verify dedicated vault provisioning, replication and recovery with synthetic notes. This proposal authorises no deployment, vault creation, data migration or cross-campaign access.
