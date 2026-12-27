# Phase 5 · Should a worker inherit its predecessor's conversation?

**Keep fresh workers and pass along the unresolved risk.** Resuming preserved the cache key and carried old tool output into a new assignment. It added 23,716 input bytes (7.5%) across this scripted sequence. A useful cache hit or avoiding one investigation could outweigh that cost. Neither benefit was observable here. ARC's current ephemeral workers do not incur the restart accounting problem below.

## What changed

[continuity.py](continuity.py) takes the B and C worker requests from the [controller replay](README.md). It checks that C receives the accepted B code. Both versions retain the same objective, evidence and assignment. The short version adds this question to the assignment.

> Read-only results leave growth unresolved. Will the index fit in 256 MiB during sustained writes if the caller retains the original million-row list?

The longer version also prescribes a workload, sampling schedule and verification procedure. Removing that paragraph makes the rendered prompts identical. Each cell uses the same source changes, real shell calls and supplied tests. The provider scripts two responses per turn, a file write with a test run, then a report. The final turn injects the observed memory failure and scripts a repair. This holds work constant and prevents any inference about autonomous discovery, recovery or submission quality.

Codex 0.180.0 ran against a loopback Responses fixture, with temporary homes, ARC's research feature settings and worker MCP catalogue, a dummy MCP callback and local workspace-write permissions. Each cell restarts the app-server after B. Both arms use persistent test threads to isolate history selection. An additional fresh ephemeral control matched the fresh opening sizes. C and its repair share a thread in every cell. Production uses isolated temporary homes and ephemeral threads. This test bypasses login and production scheduling. It does not grant authority to resume across assignments.

## Input through repair

The middle columns sum the two provider request input arrays per turn, in bytes after ARC's canonical JSON encoding. The opening prompt is already included. Paths, IDs and tool timings can cause small variations. These are worker measurements only, distinct from the [phase 4 renderer comparison](context.md).

| History | Handoff | C prompt | B | C | Repair | Total |
|---|---|---:|---:|---:|---:|---:|
| Fresh | Risk | 8,089 | 98,101 | 106,614 | 109,812 | 314,527 |
| Fresh | Protocol | 8,450 | 98,101 | 107,336 | 110,531 | 315,968 |
| Resumed | Risk | 8,089 | 98,101 | 118,472 | 121,670 | 338,243 |
| Resumed | Protocol | 8,450 | 98,101 | 119,194 | 122,391 | 339,686 |

- The short handoff saves 361 bytes on opening, about 1,440 over four subsequent inputs, under 0.5% of the sequence. The important live question is whether delegation avoids duplicate investigation.
- Resuming grew C's first input from 52,770 to 58,699 bytes. The preserved prefix matched 48,546 of B's 48,547 bytes. Fresh inputs differed near the start at an item ID. Excluding top-level item IDs for comparison, they still shared 44,984 bytes. Neither match length nor cache-key equality proves a cache hit.
- Removing the ARC MCP launcher in an ephemeral control reduced C's opening by just 12 bytes. The first two Codex items alone occupied 20,027 and 18,490 bytes in both cases. These scripts never looked up an MCP action. This isolates initial catalogue exposure on this CLI, leaving later discovery and actual tool responses unmeasured.
- A marker in B's tool output reappeared only on resume. A changed grant, outdated evidence or untrusted output could therefore affect the next task even if the new prompt is correct.

## Usage across restarts

The fixture supplies 37 input, 9 cached input, 11 output and 4 reasoning tokens per response. Two responses should yield 74 input, 18 cached, 22 output and 8 reasoning per turn. On resume, starting from zero returned **148, 36, 44 and 16** for C. Step telemetry still marked the trace complete because it shared the same starting assumption. Restoring B's exact cumulative counters before C returned the expected deltas for C and the repair. These invented counters test accounting only. This finding cannot explain historical ARC spend.

For any future resume path, bind the last settled totals to the exact thread and operation, reconcile interruptions before restarting, and refuse ambiguous deltas. Independently verify the campaign, role, account, grants, workspace, revision and retention policy. A fresh assignment should carry only approved evidence when those boundaries change. Preserve independent evaluation.

## Reuse the method and rerun the checks

[growth.py](growth.py) uses two public-fixture implementations, a single dictionary and a separate dictionary for new keys. Each passed the supplied lookup tests and a shared duplicate/update/delete smoke check. The [existing stress probe](stress.py) ran each candidate separately with one million rows and one million 30/40/30 operations under a 256 MiB container limit. Every put introduced a new key.

| Candidate | Original list released | Original list retained |
|---|---:|---:|
| Single | Verified, 258,220 KiB | OOM kill after the 950,000 checkpoint |
| Split | Verified, 218,232 KiB | Verified, 251,140 KiB |

Peaks are process maximum RSS for successful runs. The container confirmed the kill. This is a diagnostic on synthetic code. No throughput claim or independent grade follows. A worker could pass the small tests while missing the material defect.

ARC already checks method eligibility under the active grant and rejects suspended methods. A [regression test](https://github.com/scrungus-homelab/arc/commit/3fe2fba) reuses one portable diagnostic across changed candidates with both matching and differing outcomes. Even with the operation held fixed, the old receipt is rejected and fresh results bind to each subject. This check and the local growth probe are separate. No new tool, checkpoint or mandatory test sequence was added.

## Reproduction

Use the [disposable database and fixture setup](README.md#reproduction) and fetch the feature branch. From the proposal checkout with that shell's temporary directory, socket, cleanup trap and test environment still active, run the following. The growth script needs a running disposable Podman VM with the exact local Python image named in the script. It never pulls an image.

```sh
mkdir "$tmp/phase5"
git archive 3fe2fba | tar -x -C "$tmp/phase5"
(
  cd "$tmp/phase5"
  export PYTHONPATH="$PWD:$PWD/tests:$tmp"
  python3 "$lab/growth.py"
  python3 "$lab/continuity.py"
  python3 "$lab/boundaries.py" --candidate
  python3 -m unittest test_goal_evidence test_evolution test_app_usage \
    test_mounted.Mounted.test_portable_experiment_and_nomination_without_grant \
    test_mounted.Mounted.test_adaptive_measurement_and_nomination
)
```

The first four continuity rows form the matrix. The last three check restored counters, fresh ephemeral threads and removing the catalogue. Keep raw inputs private. The revision reproduces this offline observation only. For the authorised comparison use the latest software, record exact versions and compare first submissions separately from repairs. Include a blind case without the risk hint to test discovery.
