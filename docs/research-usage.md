# Investigating ARC overhead

On a controller checkout with read access to a migrated database, run
`python -m arc_lab.controller.research_usage CAMPAIGN` with the usual PostgreSQL
environment. This is an offline operator report. It makes no model requests.

- `arc_work.admission` records the choice before the cursor moves. A ready sample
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
