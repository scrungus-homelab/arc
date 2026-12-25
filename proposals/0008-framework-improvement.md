# 0008 — From campaign findings to ARC improvements

**Status** Proposed · **Date** 2026-12-24 · **Baseline** [84e47c9](https://github.com/scrungus-homelab/arc/tree/84e47c9)

**Decision requested** Trial a private, manual process for reproducing a campaign finding with synthetic inputs. Decide whether to run a dedicated ARC research campaign after evaluating that trial.

## Executive summary

A campaign can expose a weakness in ARC itself. An analist who sees repeated investigations can help the mastermind redirect effort immediately. A framework maintainer needs a different kind of evidence to decide whether ARC should change for everyone.

Start with one question that can be tested in a clean checkout without access to the originating campaign. Keep the source finding private. Give reviewers a synthetic reproduction and a way to disprove the diagnosis. Only after explicit review and permission to share may a reproduction enter a separate ARC research backlog. The main risks are disclosing private research and turning a local preference into a global default.

## Which problem belongs where?

| Observation | Local action | Possible framework question |
| --- | --- | --- |
| A worker repeats a failed idea | Link the earlier evidence in its next briefing. | Can both roles retrieve a relevant finding beyond the first page of results? |
| Repeated retries delay a promising investigation | The mastermind adjusts priorities. | Under a fixed allowance, can a retry indefinitely displace eligible work? |
| A benchmark omits a supported input | Improve the product evaluator under [0001](archive/0001-adaptive-evaluators.md). | Only investigate ARC if a reusable mechanism, such as evidence attribution, is implicated. |

The [research graph](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/docs/research-director.md) and [MCP tools](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/arc_lab/controller/mcp/registry.py) support campaign research. This proposal adds no cross-campaign read access. [0002](archive/0002-campaign-knowledge.md) may retain the local lesson. Neither its knowledge backend nor implementation of 0001 is required for a manual trial.

## Extract a question without exporting the campaign

1. **Keep the original private.** The analist records a finding and the mastermind can act on it immediately. A campaign owner may nominate a general question. Store the mapping from the finding to the review draft only inside that campaign.
2. **Rebuild the example.** In a clean ARC checkout, use bundled fixtures or newly written synthetic data. Describe the expected behaviour, the observed behaviour, the tested ARC revision, the command to reproduce it and a control that could falsify the claim. Include only results from the synthetic run.
3. **Review the exact material.** Keep the draft private until the owner approves its contents and destination. Review the diff, fixtures, output and metadata. Exclude source identifiers, private paths, product code, prompts, logs, raw measurements, credentials and protected examples. A changed draft or destination requires fresh approval. If a safe reproduction is impossible, keep the finding local.
4. **Repeat independently.** A maintainer runs the approved example without the originating deployment. Record whether it reproduced, failed to reproduce, exposed unclear requirements or duplicated an existing case. A negative result closes or revises the framework question without invalidating the local finding.

No automatic issue creation, telemetry collection, shared vault or transfer of campaign credentials is required. A private draft grants no permission to share it. Withdrawing an unshared draft stops the process. Once shared, preserve an audit record and request withdrawal at the destination if necessary. Copies may persist.

## Worked example and first testable slice

Use the existing [turn MCP tests](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/tests/test_turn_mcp.py) as a starting point. Construct a disposable campaign with enough synthetic findings to exceed one result page. Put one matching record beyond the first page and a decoy in another campaign. This is a test hypothesis, not a claim of an existing bug.

- Query through the supported interface as each permitted role, follow continuation fields and compare the collected identifiers with the expected set. Repeat with a single page as a control. Require no foreign records, omissions or duplicates on a fixed dataset.
- Repeat from a clean checkout using only the synthetic fixture and instructions. If both runs pass, record the negative result. Do not manufacture a framework change.
- Insert a synthetic private marker in the source-only record. Verify it and all source references are absent from the review draft. Exercise rejection, withdrawal and editing after approval. In this rehearsal keep all materials local and simulate the destination.
- Record reproduction effort, discrepancies between runs and any disclosure risks reviewers caught. Decide whether a queue or dedicated campaign would save meaningful work compared with ordinary issue review.

## A separate research campaign for ARC

If enough reusable questions emerge, a separately approved campaign could compare changes to ARC using only reviewed synthetic cases. Start with one question and a fixed baseline. Compare candidate and baseline under equal resource limits. Track task success, false positives, missing evidence and compute cost. Hold back independent cases to test whether an apparent gain generalises.

Run candidate ARC code in a disposable test environment. Keep the supervising controller, evaluation rules, approval records and credentials outside candidate control. Never let a candidate replace its own evaluator or change the running controller. Stop on isolation or accounting failures. Discard the test environment and retain the evidence needed for review.

A successful result may support an ordinary reviewed ARC change under the [research integration rules](https://github.com/scrungus-homelab/arc/blob/fc92b45ca2af4f64775264a4c94cdd0f0bea90ef/docs/research-integration.md). Require human review for production changes. No automatic merge, deployment, new campaign, spending or changes to other users’ defaults follow from this proposal.

## Decisions after the trial

- Are enough findings reproducible across clean environments to justify a dedicated campaign?
- Who maintains the synthetic cases and independent checks as ARC evolves?
- Which outcomes justify a framework default, an optional capability or a local recommendation?

**2026-12-24** — Proposed separately so campaign-level process improvements can proceed under 0001 without an export mechanism.
