# Investigating ARC overhead

On a controller checkout with read access to a migrated database, run
`python -m arc_lab.controller.research_usage CAMPAIGN` with the usual PostgreSQL
environment. This is an offline operator report. It makes no model requests.

- The controller records its choice in `arc_work.spec` under `research_admission`
  before the cursor moves. It excludes this field from model requests. A ready sample
  of two means at least two. Inspect work state separately. A reservation need
  not launch a turn. Only recorded invocations appear in the report.
- Each invocation contributes input plus output once. Cached input and reasoning
  are subsets. The sealed receipt and ledger govern charges. Unknown use stays
  unknown. Older turns may have no trace or admission.
- Each change in cumulative provider usage ends one interval. Events carry a
  turn-local number, kind, phase and elapsed milliseconds. A running command
  can span several intervals. Command time counts the union through the last
  observed boundary. Events after that boundary have no assigned cost. The
  provider exposes no reliable polling signal here.
- Labels describe observed activity near a usage update. A capacity query
  counts as administration even if justified. Commands and messages alone
  leave intent unknown. Multiple categories are mixed. Incomplete or
  inconsistent evidence falls back to unclassified usage. Overflow keeps
  at most 128 intervals, 256 item mappings and 32 KiB per turn.
- Repeated references identify successful reads of the same research record
  by different roles on the same base, in receipt order. Check the assignment,
  evidence and any change in decision before attributing duplication.
  Review and replication are marked for independent verification. This
  cannot identify arbitrary shell reads, redundant reasoning or wasted turns.

## Read the trace

Each reported turn includes its recorded wall time and the number of controller calls by tool. The controller and the provider observe different parts of a request. A tool can fail before reaching the controller. One usage interval may include many calls or none. Compare the two records before concluding that a call was repeated or lost.

For a reconciled trace, read `timeline` in order. Each entry gives the duration since the previous usage boundary, raw tokens, cached input, a category, the observed kinds of activity and lists of completed and failed events. An open shell counts as observed even during an interval without a new event. A completed tool invocation can return a pending disposition. Check settlement separately. `elapsed_ms` groups these same durations by category. Whole-turn `wall_ms` can also include setup, the final response and teardown. Concurrent commands can overlap inference. Never add command time to elapsed time.

During an active research reply, the launcher separately counts usage notifications and MCP completions for up to eight other thread and turn pairs. `outside.streams` lists the anonymous pairs in first-observed order. Each has a scope, update count, peak cumulative raw total and completion count. Duplicate notifications count as updates. A peak can include earlier work on the same thread. **Do not sum peaks or add them to receipts.** Investigate nonempty streams and dropped observations before comparing spend. A null or absent field means unavailable. This diagnostic requires a retained trace and does not recover usage after a missing terminal receipt.

Research threads are ephemeral. The launcher discards the temporary Codex home on exit. The receipt can include the last 64 completed shell or file-change items, with at most the last 512 characters of output per item. Secret filtering can clear this log. The timeline contains no command text, raw provider IDs, tool arguments or reasoning. It cannot establish the purpose or value of a command from elapsed time alone. Pod termination output transports a result reference. It is not a transcript archive.

For example, if a command starts in interval 2 and finishes in interval 4, all three intervals show `commandExecution`. Only interval 4 shows its completion. The three token totals belong to those model intervals. Use `observed_command_ms` for elapsed shell time and the recorded report and changes to assess what the agent accomplished.

When a count or time interval needs more context, enable [workspace debug mode](debug.md) before the next authorised reproduction. The private replay pairs visible activity with usage intervals and the launcher receipt. Earlier turns cannot be backfilled.
