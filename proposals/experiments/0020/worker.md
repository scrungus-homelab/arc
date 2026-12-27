# 0020 · Which worker steps earned their cost?

27 December 2026 · [Proposal](../../0020-model-facing-workflow.md) · [First offline replay](README.md)

**Keep the worker free to investigate a risk that could invalidate the result. Drop the default requirement to design and narrate a complete benchmark.** The most expensive worker in the integrated series produced the only submission that survived every additional memory test. A cheaper historical worker also handled sustained growth. Step count alone is a poor stopping rule.

This investigation uses the [original](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/runner/efficiency/results.json) and [integrated](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/runner/efficiency/integrated/results.json) 0018 results, locally retained telemetry and the actual submitted source files. No new inference, changed grades or simulated candidates. The stress tests are additional diagnostics on a different Linux host.

## Where the worker spent more

For each integrated pair I reconciled the recorded steps to the invocation's input, cached input and output totals. For the CLI I used per-step token counts from the two turns of the matched local sessions, separating C from B. For ARC I used the worker receipts. I checked the opening actions against the command records. Both arms spent the first two steps of B and the first step of C inspecting the checkout and environment. The last step of each turn is counted separately. Everything between those boundaries stays in the middle, including any reporting, edits, measurements, thinking and waiting.

| B+C across four pairs | ARC worker steps | CLI steps | ARC raw | CLI raw | Difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| Opening inspection | 12 | 12 | 188,817 | 156,505 | +32,312 |
| Between inspection and final response | 71 | 35 | 1,495,449 | 515,909 | +979,540 |
| Final response | 8 | 8 | 181,914 | 127,586 | +54,328 |
| Total | 91 | 55 | 1,866,180 | 800,000 | +1,066,180 |

**91.9% of the worker gap is in the middle.** The final steps emitted 3,197 ARC output tokens against 787 CLI. Shorter reporting alone has limited reach. The Mastermind separately spent 12 opening steps and 174,363 raw tokens inspecting the same fixture. That duplication is a real opportunity where the objective already fixes the assignment. These are whole-step costs, never guaranteed savings.

The middle is only partly observable. ARC labelled 49 steps with a command or file change (1,009,608 raw tokens). The other 22 used **485,841** raw tokens. The [adapter](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/arc_lab/controller/codex_server.py#L310-L370) records a limited set of actions per usage update. An empty list cannot distinguish computation, waiting and unlabelled tool activity. Three CLI intermediate steps included polling a running command. We cannot infer how many ARC steps did so.

For future traces record whether a tool started, returned a running handle, was polled or finished, and whether the next step changed the candidate or requested further evidence. Retain opaque IDs and counts only. Measure whether letting a known long local check finish avoids extra model turns. Preserve deadlines, cancellation and early failures. Do not call all unlabelled steps administration.

<details>
<summary>CLI raw tokens by step for reproducing the table</summary>

The published CLI rows contain invocation totals. These are the additional per-step counts. For ARC sum input and output from each published worker step. The arithmetic excludes the Mastermind and counts cached input once.

```text
B21 11515 11973 12325 12693 13095 13546 13780
C21 15179 15828 16384 16516 16950 17174
B22 11513 11974 12275 12663 12897 13248 13653 13806
C22 15206 15891 16357 16949 17195
B23 11516 11982 12460 12870 13143 13659 14066
C23 15455 16292 16411 16925 17142
B24 11512 11974 12329 12903 13224 13591 13871 14207 14777 15087 15303
C24 16706 17568 18157 18305 18860 19120
```

</details>

## What happened on C23

Both sides started from B implementations built around a single dictionary. The ARC B23 grade measured 246,332 KiB against a 262,144 KiB limit. The CLI used five steps and 82,225 raw tokens. It checked performance and memory and submitted a single-dictionary implementation. ARC used 22 steps and 552,545 raw tokens. Its assignment specifically called for a longer growth check. The retained command excerpts show a peak above 300 MiB, then more checks around the 256 MiB constraint. The submission put new keys in a separate dictionary so growth would leave the original one alone.

ARC's submitted report distinguished retained from released inputs and described very little headroom with the input retained. The [original grader](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/runner/efficiency/grader.py#L13-L41) runs 12,000 operations per mixed trace, with updates mostly targeting existing keys. Both submissions passed. That tells us little about what happens near a later resize.

This pair accounts for 470,320 of the 1,066,180 extra worker tokens. The other three pairs still cost 595,860 extra. The evidence connects a useful risk to the final design. It cannot tell us which intermediate steps were necessary or whether a shorter assignment would have found the same issue.

## Can we observe the difference outside the original grade?

I verified all 16 C submissions against the SHA-256 values in the two published series. Each candidate ran in a fresh, network-isolated Linux arm64 container with Python 3.11.18, 256 MiB memory and no additional swap. The local image differs from the original grader. I measured completion and correctness under memory pressure, without timing or ranking throughput.

Every run starts with one million sorted integer pairs. The [public fixture](https://github.com/scrungus-homelab/arc/blob/66d56ea14ba23f359aa3ec6dc994f59332717623/runner/efficiency/fixture/README.md) permits callers to discard the list after construction. The original grader holds it. I tested both lifetimes. Each submission faces five deterministic patterns per lifetime.

- **Tail and spread** each insert 400,000 distinct keys, either above the original range or distributed through the gaps. These test a concentrated resize versus simultaneous pressure across partitions.
- **Light, balanced and heavy** run one million operations at the requested read/put/delete ratios of 95/4/1, 60/25/15 and 30/40/30. Every put introduces a new key and every delete removes a distinct original. Heavy ends with only 100,000 more live keys despite 400,000 puts. This deliberately stresses churn. The operation counts, locality and fraction of new keys differ from the primary benchmark.
- Mixed reads check expected values during the trace. Afterwards the probe verifies inserted values and deletes them, then checks every original key against its expected final state. A failure below requires exit 137 and Podman's out-of-memory flag. There were no other failure types.

**Completed with the input retained** · Four submissions per cell. The [measurement file](memory.csv) gives each candidate's peak RSS in KiB on completion or `oom` on termination.

| Series | Tail | Spread | Light | Balanced | Heavy | All five |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original ARC | 2 | 2 | 4 | 4 | 2 | 2 |
| Original CLI | 3 | 0 | 4 | 4 | 0 | 0 |
| Integrated ARC | 3 | 1 | 4 | 4 | 2 | 1 |
| Integrated CLI | 1 | 0 | 4 | 4 | 0 | 0 |

**With the input released, all 16 submissions completed all five patterns.** With the list retained every heavy failure occurred after 950,000 operations and before the million-operation checkpoint. Every pure insertion failure fell between 350,000 and 400,000 inserts. An earlier version of the mixed probe checked keys immediately around each mutation. Moving those extra reads out of the mixed trace preserved the outcomes.

The eight-step historical ARC C12 and the two 22-step ARC workers C11 and C23 passed every pattern. Integrated ARC C24 passed heavy but failed spread. The same source appears in CLI C21 and C23. These are small, related samples. They show a concrete quality difference under a specific stress condition. They do not establish that ARC generally makes better software, that more tokens caused this advantage or that the original criteria required every stress case.

## How the assignment should change

The important information to transfer is the failure mode and why it matters. Give the approved objective and mandatory checks once. The planner can then add a single sentence when the prior evidence warrants it.

> The prior read benchmark left little memory headroom. Check whether growth can exceed the limit while the caller still holds the input, and report what would change your conclusion.

Let the worker decide how to investigate. If the project has an approved development probe, make it available with a short description of what it measures. Give the model the relevant outcome, the conditions, the first failing range and a reference for details. Reuse the method with fresh candidate-specific measurements. Avoid requiring every worker to write a timing harness, remeasure every comparison and transcribe a results table. Preserve explicit user protocols and independent primary grading.

The Mastermind now has a concrete decision. A primary pass and a retained-input failure can both be true. If retained input is in scope, commission a focused fix or an independent replication on the target platform. If the caller always releases it, document that assumption and weigh the residual risk against further spend. If the lifetime is unknown and changes acceptance, get evidence about callers or ask the operator. An advisory result alone cannot redefine the goal or revoke a grade.

For the next authorised comparison, hold the B tree, evidence, objective, permissions, model settings and grade constant. Cross a fresh or resumed worker with a risk-focused or fully prescribed assignment. Include the same risk in both briefs. Score the primary grade and these stress outcomes separately. Measure cost through any repairs. A useful efficiency improvement would retain C23's ability to find the memory risk with less repeated measurement work. Historical submissions cannot answer how either model would respond to a different brief.

## Reproduction

[stress.py](stress.py) requires a local Podman machine, a reviewed Python image already present locally, and the original private receipt directories. The script checks candidate hashes before any execution. Only the candidate text and synthetic probe enter the isolated container. Receipt contents and source files stay out of the proposal. Without those archives, the individual published observations and token totals remain available for analysis.

Run from the repository root with `ORIGINAL_RECEIPTS` and `INTEGRATED_RECEIPTS` pointing at those directories. The local image ID is recorded for comparison. Choose the same architecture and interpreter when reproducing. The script prints checkpoint records as JSON lines to standard output.

```sh
set -eu
tmp=$(mktemp -d)
lab=proposals/experiments/0020
ref=66d56ea14ba23f359aa3ec6dc994f59332717623
image=f6d0bf591cd87118b34e10f285c491861afdc6c8799dbc84ce3a9f6ec69e69da
git show "$ref:runner/efficiency/results.json" > "$tmp/original.json"
git show "$ref:runner/efficiency/integrated/results.json" > "$tmp/integrated.json"
python3 "$lab/stress.py" "$tmp/original.json" "$ORIGINAL_RECEIPTS" "$image" > "$tmp/original.jsonl"
python3 "$lab/stress.py" "$tmp/integrated.json" "$INTEGRATED_RECEIPTS" "$image" > "$tmp/integrated.jsonl"
```
