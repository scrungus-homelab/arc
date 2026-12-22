# Offline exploration rehearsal

From the ARC root, use the controller Python environment, Git, and a disposable
PostgreSQL database selected by libpq. The fixture creates and drops a unique
schema and uses a temporary local Git remote. Do not target a live database.

```sh
ARC_TEST_POSTGRES=1 python -m unittest discover -s tests -p test_exploration.py -v
```

Without the flag only the CPU benchmark and scripted planning checks run.
No network, subscription, cluster, GPU or live repository is required.

The synthetic repository starts with a linear membership search. Two
investigations compete for priority. The first introduces a lower-bound
kernel, its adapter and a selector. Sorting before each search costs more
comparisons than scanning. A read-only workload profile then checks ordering
and duplicates. The director combines both observations and resumes the
rejected snapshot, changing just the adapter. Publication must include the
inherited kernel and selector, leaving main unchanged.

The worker uses scale 64. The separate grader runs both programs in fresh
Python processes at scale 257, checking 30 queries against a membership
oracle. Only correct answers with strictly fewer key comparisons qualify.
Process CPU nanoseconds cover the workload loop and are diagnostic only.
The benchmark executes only this fixture's three known source trees.
It is unsuitable as a sandbox for external code.

The integration test replaces Job dispatch and inference with deterministic
scripts. It reconnects a new controller to the same PostgreSQL schema during
the first evaluation, then verifies job identity, receipts, graph retrieval,
dashboard data, artifacts and Git publication. It does not restart the
database server. The six synthetic receipts carry three test units each.
These are ledger fixtures. They provide no estimate of model use, cost,
cluster resource consumption or autonomous research effectiveness.
