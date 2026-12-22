# Research director rehearsal

The feature build at `ccebd11` ran in a dedicated Argo CD application with a fresh PostgreSQL database. [Open the dashboard capture](research-demo.png). The GitOps [rehearsal guide](https://github.com/scrungus/homelab/blob/feature/arc-research-director/staging/arc-synthetic/README.md) describes isolation and local access. Follow the [operating guide](research-director.md) for product onboarding and migration.

## What happened

The [CPU campaign](../runner/exploration/README.md) starts with competing ideas about sorting and existing order. An offline director delegates two directions. The first worker builds three files. Its preprocessing costs more comparisons than the reference. A second investigation produces an input profile with no source changes. The director combines that profile with the earlier result, reuses the rejected implementation and removes redundant work.

| Independent workload | Comparisons | Decision |
| --- | ---: | --- |
| Linear reference | 1,416 | Baseline |
| Sort per lookup | 1,883 | Rejected |
| Reuse the ordered input | 125 | Accepted on temporary research branch |

All 30 membership answers matched the oracle for each candidate. Both grades used the same larger workload. These figures measure one algorithmic property of the synthetic programs. They do not measure general research effectiveness. The old single replacement protocol cannot express this multi-file lineage or the report-only trial. There was no matched-budget model comparison against that protocol.

The dashboard retained 20 nodes, 25 relationships, two evaluator records and one acceptance from the original run across subsequent upgrades. Six scripted turns settled 18 test units. The demo uses actual Python processes, temporary Git and PostgreSQL with scripted inference and deterministic Job observation. The grader runs known fixture programs in fresh processes. No model was responsible for the reported algorithm choices.

## Separate checks

- 162 Linux tests, three PostgreSQL bootstrap tests, the local CPU quick start and a Chromium interaction test passed. The live dashboard was also checked at widths of 390 and 1,280 pixels.
- Applying the new schema twice over a disposable instance of the previous schema preserved the seeded campaign fields, usage rows, work records and evidence. An active pre-upgrade subscription operation now prevents migration.
- The integration suite replaced a controller connection during an in-flight grade. On k3s a separate one-unit CPU Job was running during a real controller restart. The same Kubernetes UID settled once and the campaign paused.
- Pinned offline sandbox Jobs ran for both roles. Separate credential-free evaluator Jobs accepted a positive control and rejected a negative control. Their receipts matched the submitted operation and payload digests.
- A local native subscription worker exercised the new prompt and result collector. A first attempt could not launch tools from an excluded home directory. After staging only the runtime outside that directory, the worker produced two files, a prose report and a finding. This used a disposable local sandbox with a different filesystem layout from Kubernetes.

## Remaining gates

The isolated rehearsal has no subscription mount, product keys or production access. It does not validate an end-to-end live subscription campaign on the new image, renewal, product-specific evaluators, GPU workloads, long-running resource usage or production rollback. Preserve all existing gates until those checks are completed. The legacy host adapters and their remaining constraints are listed in the [contract audit](legacy-contracts.md).
