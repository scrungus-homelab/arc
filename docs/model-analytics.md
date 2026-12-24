# Model analytics

Open a campaign's research graph, expand **Progress & usage history** and select **Model analytics**. The comparison covers native subscription attempts across the campaign, independent of search, graph pagination and the recent activity limit. Select a report, decision or evaluation to inspect the operation's individual turns. The investigation link leads to the original direction and its connected reports.

## Compare effort settings

Start with sample sizes and the types of work attempted. Compare attempts per task, tokens per task and the number of independently passing investigations. Tokens per pass sums metered worker tokens across the group, including unsuccessful attempts and knowledge-only work, then divides by the number of distinct investigations with a pass. With planning includes the mastermind turn on each corresponding operation. Unassigned planning turns appear in mastermind totals only. Missing receipts suppress affected cost ratios.

For example, two low-effort attempts costing 700 tokens each for one pass cost more than a single 1,100-token medium attempt for one pass. This example uses invented numbers. Differences in tasks, evaluation coverage, package, cache, time period and sample size can explain observed differences. ARC does not change settings automatically.

* A finished turn means the launcher returned a valid result. It says nothing about whether the implementation passed. Only independent pass/fail evaluations enter the pass denominator. Ungraded reports and measurement-only work are not failed evaluations. Acceptance is a separate event.
* Repeated worker operations with the same investigation ID form one task. A retry under another profile puts that task in the mixed column. New investigations and deliberate replications keep their own IDs. Mastermind turns are counted individually. A journal replay adds no new attempt.
* The requested model and effort are frozen at dispatch. The reported model is available only if Codex supplies an unambiguous structured model field. Historical subscription defaults stay unresolved. Visible reconnect messages are a lower bound on transport retries. Error events can also reflect terminal failures.
* Input includes cached input and output includes reasoning where the CLI supplies those breakdowns. The ledger charges input plus output once. Unknown usage remains unresolved. A pre-launch login failure has no metered receipt.
* The launcher samples the default account's seven-day window before and after inference under the existing profile lock. It keeps only percent used, reset time and observation time. The delta is in percentage points. Missing windows, reset changes and decreasing counters produce no delta. Rounded values, lag and concurrent use outside ARC prevent exact per-turn attribution. Never infer a token allowance from these observations.

## Storage and rollout

The additive migration backfills dispatch settings and worker investigation IDs from saved work specifications. It leaves original receipts and budgets intact. The PostgreSQL view `arc_invocation` joins turns to the existing ledger by campaign, operation and role. Each row exposes the requested settings, outcome, optional receipt details and telemetry. Graph queries associate evaluator nodes by operation. The launcher seals known receipts before sampling again, so a crash during the second read can lose a sample without replaying paid work.

Deploy matching controller and launcher builds before enabling a worker override. Verify an authorized turn's requested profile and sample coverage before interpreting comparisons. Unavailable telemetry does not block admission or change accounting.
