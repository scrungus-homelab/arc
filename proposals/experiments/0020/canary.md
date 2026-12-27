# Pair 31 · Interrupted canary, 27 December 2026

**Exclude this attempt from the matched series.** ARC passed B. C stopped before submission and standalone Codex never started. The [follow-up investigation](post-canary.md) identified adapter faults and additional handoff failures. There is no valid estimate of the effect of 0020 relative to current Codex or main.

The [candidate](https://github.com/scrungus-homelab/arc/tree/79bd46c) included the deployed main revision `e1c5bf9`. ARC went first. The local mounted controller used Python 3.12.11, PostgreSQL 16.2, real app-server turns, GPT-6.3 Astra at medium effort and the original synthetic B and C objectives. Production used a Linux subscription image with CLI 0.173.0 and two configured subscription slots. This adapter used CLI 0.180.0 on macOS, serial execution, disposable Git, a local MCP socket and a separate Linux grader. No Kubernetes campaign ran. The known-broken control failed, both positive controls passed and grader hashes matched the historical harness.

## Where B grew

The comparison column is the [four-pair integrated series](https://github.com/scrungus-homelab/arc/blob/66d56ea/runner/efficiency/integrated/results.json). All figures below count input plus output once. Cached input is already part of input.

| B | Integrated mean | Pair 31 receipts |
|---|---:|---:|
| Mastermind steps | 5.5 | 4 + 19 |
| Worker steps | 10.75 | 14 |
| Mastermind raw tokens | 72,064 | 44,615 + 253,598 |
| Worker raw tokens | 157,357 | 227,152 |
| Total raw tokens | 229,421 | 525,365 |
| Cached input | 196,285 | 495,212 |
| Uncached input | 30,236 | 25,584 |
| Output | 2,900 | 4,569 |
| Weighted credits at historical weights | 10.91 | 14.64 |

The planner accounts for 76.4% of the increase. Its second opening used 11,103 input tokens against an integrated mean of 11,997. The worker opened at 11,419 against 11,989. Smaller openings could not compensate for 37 model steps instead of 16.25. Each additional step processes context again. The raw increase was concentrated in cached input. Weighted spend rose 34%, compared with 129% more raw tokens.

- The temporary CLI installation initially lacked its companion tool host. The first planner turn reported a blocker and made no assignment. The scheduler admitted an idle review. Both helpers were restored during that second turn. Removing only the first receipt would leave 480,750 tokens, but that is still a contaminated observation.
- The second planner turn made 11 controller tool calls, including capacity, two overlap checks, two tool searches, research reads, assignment and goal review. Some work followed the blocker. Calls do not map one-to-one to model steps. C's planner also made 10 calls over 11 steps, totalling 186,010 tokens. The offline scripts demonstrated a shorter path was possible. They did not predict the actions of a live model.
- The B worker made 11 controller calls. Seven repository reads failed. A further read failed during C. Full repository reads bypassed the local checkout adapter and required an unavailable Git transport. The files were present in the shell workspace. The B worker also tested compact and sparse designs and ran the supplied tests. The amount attributable to recovery is unknown.
- B passed independent grading at 2.54× aggregate reference throughput, 1.71× on its weakest workload and 190,920 KiB peak RSS. Five samples per workload ran on the original Python 3.11.18 image with one pinned CPU, no network and 256 MiB memory. No completed C result or growth grade exists.

## Accounting and next decision

Four completed receipts total 711,375 tokens. The interrupted C worker last reported 165,848. Seven interleaved usage notifications during the second B planner invocation did not match the main turn's cumulative steps. Their separate sequence reached 80,659. The local observer recorded totals without a thread identifier, so their provenance and overlap remain unverified. Budget protection counted that entire amount, giving 957,882 provisionally against 1,000,000. The guard stopped C without a terminal receipt. Exact spend remains unresolved. Do not infer an unused allowance or retry automatically.

Before another paid attempt, require actual shell execution through a loopback fixture, read checks on all three files through both normal and full repository paths, and thread-scoped accounting with a reconciled terminal receipt. After the stop, the restored binary passed the offline command fixture. A corrected local repository binding passed 24 offline MCP reads across both roles and stages. No paid retry followed. Keep the interrupted attempt visible and separate from any future matched series. Choose explicitly between testing the shipping runtime and the latest CLI.
