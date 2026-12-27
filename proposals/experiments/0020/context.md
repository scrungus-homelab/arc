# 0020 · What did shorter research prompts change?

27 December 2026 · [Proposal](../../0020-model-facing-workflow.md) · [Code changes](https://github.com/scrungus-homelab/arc/compare/992a465...255ec92) · [Replay](context_replay.py)

**The four opening prompts shrank by 39.9% in the scripted B→C sequence.** The source files submitted to grading, tool catalogues, scoped calls and graph counts stayed the same. This measures the text ARC controls. It leaves actual provider token use, cache reuse, autonomous decisions and research quality unmeasured.

## Results

The baseline includes phases 1–3. All three builds ran the [existing controller replay](README.md#what-the-controller-actually-requires) on synthetic data with disposable Git repositories and PostgreSQL. The first stage optimises reads. The second starts from the accepted change and adds updates. Each stage has one Mastermind and one worker. The table counts bytes from `session.prompt` for the path with three planner calls across both stages.

| Opening prompt | [Phase 3](https://github.com/scrungus-homelab/arc/tree/992a465) | [Verified references](https://github.com/scrungus-homelab/arc/commit/dce3483) | [References, shorter instructions and warnings](https://github.com/scrungus-homelab/arc/commit/255ec92) |
|---|---:|---:|---:|
| B Mastermind | 9,507 | 8,066 | 4,731 |
| B worker | 7,828 | 5,767 | 4,280 |
| C Mastermind | 14,203 | 11,851 | 9,384 |
| C worker | 12,281 | 9,489 | 7,939 |
| **Total** | **43,819** | **35,173** | **26,334** |
| Reduction from phase 3 | — | 19.7% | 39.9% |

The first change saved 8,646 bytes. The second saved a further 8,839. In a separate [bounded handoff](decisions.md#delegation) the combined prompt size fell from 14,186 to 9,082 bytes (36.0%). The four B→C variants still made 10, 3, 2 and 9 scripted planner calls respectively. Shorter prompts alone did not eliminate a call. Each path recorded four usage receipts, two worker reports, two decisions and two simulated acceptances. The fixture supplies the candidate code and verdicts. The result cannot show that an autonomous worker would produce the same implementation.

Clean archives of all three commits reproduced the table. The nine delegation scenarios produced the same scripted traces before and after phase 4. The targeted Python suites passed (264 tests in the broad run), as did the public documentation checks. This was a macOS controller rehearsal with local fixtures. No live campaign, deployment or Linux release validation was performed.

## What each role sees

- The renderer works on a copy after removing workspace files. A matching goal can refer to the objective. The assignment remains in full, including any distinct reason. Exact matches for editable targets and grading checks refer to their canonical fields. Scheduling state and revisions remain on the frontier.
- Repeated edges and identical outcome or digest records can be represented once. A 1,200-character excerpt refers to the plan only for the same investigation and matching text. Two records sharing the same prefix stay distinct. A full-length excerpt is marked as possibly truncated. Agents can page through history and inspect eligible records or evidence by ID.
- The planner gets additional instructions as the relevant work appears, including upstream conflicts, method proposals and measured outcomes. Workers get the procedure for integration, report-only measurement or environment recovery when applicable. The independent reviewer retains explicit assessment and objection duties. Scope, untrusted content, credential handling, network restrictions and primary grading remain protected.
- ARC exposes the stale marker on grades and the last independent concern with its original sources, revision and base. A newer assessment clears a superseded concern. Tests cover an objection buried by 30 later records, another campaign, private evaluator data, sparse workspaces, recovery, pending writes and contradictory evidence. A bounded history still requires a scoped read when critical evidence is absent or unclear.

## What about caching?

The renderer places stable guidance before per-turn grants and puts the mission and scope ahead of the changing graph. The role catalogues were byte-identical across builds. The measured common text prefix across all four prompts grew from 16 to 375 bytes. Comparing B to C for the same role, it **fell** from 5,913 to 2,385 bytes for the Mastermind and from 2,929 to 1,437 for the worker. There is less repeated guidance to reuse, and the later stage needs additional procedures.

A common byte prefix is only a property of the rendered text. Provider serialization, tool placement, thread continuity and routing also matter. The loopback provider supplies fixed usage counters, so its cache figures cannot answer this question. In an authorised run compare cached and uncached inputs, output, total spend and verified outcomes per role and across the team. Check whether a shorter opening causes extra reads, repairs or missed evidence.

## Reproduction

Fetch the implementation branch. Start with the [disposable socket and fixture setup](README.md#reproduction), keeping the exit trap active. Run the following from the proposal repository inside a subshell so the original PostgreSQL cleanup remains in effect. Each output directory holds synthetic prompts, catalogues and per-path results. Use a fresh temporary directory for a new comparison.

```sh
for rev in 992a465 dce3483 255ec92; do
  out="$tmp/phase4-$rev"
  mkdir -p "$out/render"
  git archive "$rev" arc_lab tests | tar -x -C "$out"
  (
    cd "$out"
    export PYTHONPATH="$PWD:$PWD/tests:$tmp" REPLAY_RENDER="$PWD/render"
    if [ "$rev" = 992a465 ]; then
      python3 "$lab/context_replay.py" > results.jsonl
    else
      python3 "$lab/context_replay.py" --projected > results.jsonl
    fi
    wc -c render/*.prompt
    if [ "$rev" != dce3483 ]; then
      python3 "$lab/delegation.py" --candidate > delegation.txt
    fi
  )
done
```

Compare the last JSON line for graph counts and exact candidate contents at grading. Compare the preceding lines per mode, excluding only `prompt_bytes`. Check catalogues with `cmp`. For the prefix lengths use `os.path.commonprefix` on raw prompt bytes. Run IDs, timestamps and commits can vary. Do not publish real campaign prompts.
