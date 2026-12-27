# What the canary trace can tell us

27 December 2026 · [Pair 31 investigation](post-canary.md) · [Operator guide](https://github.com/scrungus-homelab/arc/blob/984a204/docs/research-usage.md)

## Four settled turns

[Run the audit](canary_audit.py) with the private canary directory as the argument and the revised ARC checkout on `PYTHONPATH`. The four terminal receipts reconcile to 711,375 raw tokens and 266.185 seconds summed wall time. The table assigns each usage interval once, prioritising command activity when several event kinds overlap. Durations end at the last usage notification in each turn and exclude 2.906 seconds outside those boundaries.

| Observed within interval | Raw tokens | Elapsed seconds |
|---|---:|---:|
| Shell open or command event, including mixed intervals | 222,434 | 131.982 |
| Only agent messages | 103,651 | 29.639 |
| Other recorded activity | 183,414 | 55.569 |
| No recorded activity | 201,876 | 46.089 |
| Total | 711,375 | 263.279 |

The B worker had a command open for 68.386 of 135.771 seconds. The output excerpts include file inspection, tests and timed comparisons of implementations. A command can overlap model activity. A long command does not, by itself, spend tokens. The primary planner traces recorded 21.198 seconds after B's successful assignment boundary and 12.021 seconds after C's, including the final replies.

**Purpose is less certain.** The existing category rules placed 484,051 tokens in unclassified intervals, 76,446 in mixed, 83,382 in coordination, 51,478 in strategy and 16,018 in administration. These rules cannot isolate the research inside a mixed interval or the intent of a shell command. Counting the administration label alone would miss framework work. Calling unclassified time waste would also be wrong.

The local guard read every usage notification before filtering and wrote only the invocation name and cumulative total. The seven unmatched readings peaked at 80,659. The interrupted C worker reached 165,848 without a terminal receipt. Neither observation belongs in the table. The historical logs cannot establish the ownership of the interleaved sequence.

## Revised candidate

- [Role guidance](https://github.com/scrungus-homelab/arc/commit/9a5691d) restores local file and test guidance, scopes remote reads, explains occupied slots and makes a committed assignment sufficient when no decision or required review remains. It preserves discretion over material uncertainty, further useful assignments, user direction, conflict checks, assessment and independent grading. The review tool now says at most once. The permission and settlement rules are unchanged.
- [Observations](https://github.com/scrungus-homelab/arc/commit/16744ef) separate the active receipt from anonymous other thread and turn pairs during a reply. Peaks are cumulative diagnostics with no authority to spend or settle. The operator report shows elapsed time and events at each usage boundary, failures, whole-turn time and controller call counts. Interleaving tests preserve the active receipt, cover duplicate updates, cap foreign streams and omit provider IDs. A complete primary trace says nothing about absent events from other sources.
- On deployed main `371d367`, the four synthetic opening prompts grew from 25,225 to 26,317 bytes after clarifying the instructions. [Four controller variants](context_replay.py) retained identical grade inputs and results. The conditional path used one planner call for B and two for C including the overlap check. All [three review paths](handoff_probe.py) reproduced the earlier result and [nine decision scenarios](delegation.py) passed. These are scripted decisions. No estimate of live savings follows.
- An isolated preview of `16744ef` passed helper checks, a loopback command and receipt test, readiness and three scheduler admission dry runs. The next commit only sorted report imports and added a documentation example. The earlier empty preview was retired. No paid turn ran. Profile pairing and synthetic Git access remain prerequisites for a real campaign.

## Debug mode and transcript replay

**Keep a full observable transcript in the private benchmark evidence store.** The ordinary research launcher uses an ephemeral thread and temporary home. It retains selected evidence, final output and bounded diagnostics. Pod logs and the terminal receipt cannot reconstruct a conversation. The local canary had no Kubernetes pods.

[Operator debug mode](https://github.com/scrungus-homelab/arc/blob/431b487/docs/debug.md) is implemented on the candidate. It defaults off. The operator attaches to one dedicated workspace before dispatch, then replays the private archive offline. This creates no new model task. Use the per-operation view to inspect instructions, visible messages and CLI summaries, commands, tool arguments and outputs, failed attempts, repeated calls, and the evidence behind the next decision. Correlate controller replies with actual settlement. A repeated action can be necessary independent verification.

### Why ordinary item events missed work

With the pinned Codex CLI 0.173.0 in the candidate image and a scripted loopback provider, we launched a background command, polled it, calculated a value with no subprocess and returned a message. Ordinary item events showed one shell command and the reply. They missed the poll and calculation as distinct calls. The recorder now requests detailed events on new debug threads and keeps only selected tool fields from those additional envelopes. All three call IDs paired with their three outputs. A receipt check on the same fixture found four intervals of 48 tokens, matching 148 input (36 cached) and 44 output (16 reasoning). The command overlapped the first two intervals. The fixture measures observation coverage. It provides no evidence for token savings.

The replay subtracts the active turn's starting counters, ignores unchanged updates and shows interleaved thread and turn IDs separately. A synthetic interleaving with a foreign reading of 80,659 leaves the primary delta unchanged. Missing records, an absent end marker or a mismatched receipt make the replay incomplete. **The seven historical readings remain unattributed.** Neither recovery of missing history nor exact per-tool cost follows from the new recorder. The launcher receipt still needs reconciliation with the ARC ledger.

### Before another live run

- Use an isolated preview based on the latest main at test time. Runtime `4864d0d` includes main `aec550a`. Readiness, image checks and server-side job admission were tested independently of inference. The recording check used an empty preview and synthetic data. No live benchmark ran.
- Obtain approval for the benchmark and the recording scope. Start the recorder before the first new thread. Keep the archive on a private encrypted operator host. Verify capture limits, pod coverage, final markers and the actual terminal receipts. Preserve unknown outcomes. Investigate gaps before attributing spend or retrying.
- Apply comparable observation to both new arms and record differences in instrumentation. Use the historical baseline already collected. Label intervals with multiple actions as mixed and inspect them manually. Review long waits, repeated reads, failures, unproductive coordination and cache misses alongside delivered quality. The archive contains no private reasoning. Redaction and output limits mean it cannot guarantee every byte of a session.

## Preflight on the paired preview

On 27 December 2026 the [isolated candidate](https://github.com/scrungus-homelab/arc/commit/1dbf601) included the 0020 changes and main at `4d4f1a1`. The operator paired the subscription and confirmed model availability. The preview was healthy with two slots, recording off and zero campaigns, work items or usage entries. The metering profile remains unverified until a metered turn settles. No live benchmark ran.

- **Runtime parity.** Verified the three pinned Linux binaries in the preview toolkit. Standalone exec and app-server use the same Codex 0.180.0 executable. The shared fleet stayed on 0.173.0. Repeat the version and image checks for both arms on the latest candidate at launch. Server-side admission checks covered planner, worker and grader jobs. A scripted provider produced three matched tool calls and outputs and 192 tokens in the receipt.
- **Repository access.** Initialised both main and the accepted research ref together on an empty private repository with only the three original A files. The registered workspace read the pinned GitHub tree through the live bridge. All 12 combinations of two roles, three paths and normal or full reads matched the expected Git blobs. Two attempts encountered transient `StaleRoutes` failures before fresh requests succeeded. Record such failures and retries during the trial. An imported bundle passed strict Git verification and the same 12 reads in the preview. Separate local A, B and scripted C fixtures passed 36 reads. Graders and controls stayed outside GitHub.
- **Independent grader.** Verified the historical harness against the original benchmark and ran five repetitions under the isolated CPU and memory settings. It rejected broken A for correctness and passed known-good B and C. B measured 2.101× overall and 1.433× on its worst workload. C measured 5.568× on the mixed workload and retained 0.956× read throughput. These checks establish grader behaviour only.
- **Budget controls.** The candidate passed 224 targeted local tests with disposable PostgreSQL and 25 additional Linux checks. Seven scripted controller tests covered exhaustion, planner and worker overruns, metered failure, unresolved receipts across restart and grade settlement. A single call can exceed the remaining budget. Verify real receipts and subsequent dispatch decisions on the authorised run before claiming live enforcement.

**The isolated workspace could not read directly.** The preview's distinct workspace identity received HTTP 403 from the shared Git bridge. Deleting the paused scratch campaign would leave this check unchanged. The separate [read-only grant candidate](https://github.com/scrungus-homelab/arc/blob/aa5ad55/docs/preview-git-reads.md) passed 34 Linux tests, a chart render with deployed values and a server-side dry run. No grant was created or shared release changed. The registered workspace approach below supersedes that proposal. Leave the Git bridge unchanged.

### Registered workspace rehearsal

Use a dedicated registered test account for the live trial. It already has GitHub access, a connected subscription and a normal dashboard. The [fleet change](https://github.com/scrungus-homelab/arc/commit/7cf0e13) allows one operator-selected workspace to run a reviewed build. The chart and account stay on the normal provisioning path. Only the runtime SHA and four image digests change. This preserves the existing database and permissions. Check the full recording scope before starting debug mode.

The [revised 0020 build](https://github.com/scrungus-homelab/arc/commit/cd03dfd) includes main at `5d001fc`. Earlier preview builds added migration 12, which prevented the fleet controller from starting again. The revised build stores admission evidence in the existing work specification and excludes it from model requests. Starting the fleet migration routine, the candidate routine and the fleet routine again on a fresh disposable database gave 11 migrations at each step. Use the registered workspace's fleet database. Do not point this build at a prior migration-12 preview or edit migration history.

The candidate passed 251 targeted tests. Four images built from one revision passed the build checks with Codex 0.180.0. Ten deployment tests and 21 private release tests passed. The selected runtime passed server-side dry-run admission with the private site settings. Evaluating the generated templates against the four personal identities changed only the five intended values for the test workspace. The local removal procedure reproduced the original configuration byte for byte. The live fleet verifier passed against the unchanged deployment.

**Rehearsal scope.** No shared release, runtime pin, campaign approval or paid inference was applied during this rehearsal. Rebuild on current main before the live trial. Recheck actual controller and provider digests, the 12 Git reads and the B to C publication procedure after activation. Drain and reconcile work before removing the pin. Verify the workspace has rejoined the current fleet.

### Registered workspace activation

On 27 December 2026 [workspace release support](https://github.com/scrungus-homelab/arc/pull/58) shipped. [Main advanced again](https://github.com/scrungus-homelab/arc/commit/85c1437) with four data product migrations. The fleet upgraded first. [The rebuilt 0020 runtime](https://github.com/scrungus-homelab/arc/commit/2af4bde) includes that main and uses its unchanged schema. The fleet, candidate and fleet again each recognised all 15 migrations on a disposable database. The new build passed 260 targeted tests, including campaign data products. The active site configuration passed 21 release tests.

After activation, all five managed workspaces passed the fleet verifier. Only the selected controller and provider changed deployment generation during pin activation. The dashboard served authenticated requests and rejected an unauthenticated one. The live catalogue job used the pinned subscription image and reported GPT-6.3 Astra with medium effort. The corresponding Linux image passed checksums and the CLI and app-server entry point checks at 0.180.0. Scheduler admission succeeded for planner, worker and grade jobs in server dry runs. Recording remained off.

All 12 direct reads through the deployed controller matched the three original A blobs, with both request modes for both roles. Full reads took roughly five seconds each. The registered account selection resolved the expected commit and both Git refs matched. No Git bridge change was deployed.

The paused scratch campaign predates the first branch. Keep its receipts and use a new campaign for the trial. A rollback-only rehearsal used the verified GitHub selection, the A objective and a zero-token budget. The live controller checked admission and reservation boundaries, quota, base resolution, repository snapshot, planning packet and mounted source bytes. The temporary file check exercised packet construction only. The independent grader remains authoritative. No campaign, approval, budget change or usage was retained.

Before dispatch, confirm the chosen stage's input. A starts from the broken fixture. B starts from the historical corrected baseline. C requires the same arm's independently verified B source and receipt. Capture the first submission before feedback or retries. Use the controller's normal accepted publication path and verify the actual research ref and ledger before proceeding to C. The rehearsal made no candidate writes. No model turn, live overrun, publication or performance comparison was exercised.

### Refresh through ARC #64

On 27 December 2026 the registered test workspace moved to [0020 at 767d9a6](https://github.com/scrungus-homelab/arc/commit/767d9a6), including [main at 4f5704a](https://github.com/scrungus-homelab/arc/commit/4f5704a). It kept the approved grader summary and recent measurement history, preserved chat resume, and excluded pre-existing chat logs from a newly enabled debug session. The prompt describes the managed network grant after the stable role text. Record network and search settings for both arms at launch because #64 changed the public HTTPS default.

All 596 Linux tests, 23 frontend unit tests and 25 browser tests passed. The subscription image verified Codex 0.180.0. The selected controller migrated to schema 16, which now matches the fleet. Use compatible current main when removing the pin. The previous schema-15 runtime cannot reopen this database.

The separate fleet build initially failed a router isolation assertion. Three direct reruns and the next fleet build passed. The failure was not explained. One live Git attempt encountered stale routes. A second completed only three of twelve checks around the router rollout. Once the fleet settled, both roles passed all twelve checks against the same pinned tree. Verify rollout stability before dispatch and retain retries in the timing record.

Server admission, the connected model catalogue, the rollback-only budget and workspace rehearsal, and the independent negative A and positive B and C controls passed. Recording stayed off. No live model turn or benchmark ran.
