# Project API v1

Keep project code in a tracked `.arc/` directory in the product Git repository. Use a separate operator-controlled state directory. Review the project and pass the full commit ID explicitly.

```sh
export ARC_HOME="$HOME/.local/share/arc"
./arc project register demo /path/to/product --revision "$APPROVED_SHA"
./arc project inspect demo
./arc project evaluate demo "$BASE_SHA" "$CANDIDATE_SHA"
./arc evidence "$RECEIPT_SHA256"
./arc project run demo --help
```

Registration replaces the named binding. It validates the manifest and stores the local repository path and approved commit. Keep that commit reachable. Each invocation loads regular files from its committed tree (16 MiB total limit). New upstream code and local edits cannot change the binding. Review and register again to upgrade. A project runs with controller privileges. Only register trusted code. Each project must define its own isolation policy for candidate execution.

Place the manifest in `.arc/project.json`.

```json
{"api":1,"name":"demo","evaluator":"sample@1"}
```

Implement two functions in `.arc/project.py`. The context exposes `home`, `repo`, `revision` and `manifest`. ARC supplies the framework and the approved package on the import path. Persist results under the supplied home. The extracted package is temporary.

* `run(context, argv)` handles project commands. Optional profile registries can call `arc_lab.cli.main(argv, profiles=(registry, setup_inputs))`.
* `evaluate(context, baseline, candidate, argv)` receives two full commit IDs and remaining arguments. Return a dictionary containing a `verdict` of `passed`, `failed` or `measured` and a nonempty JSON object called `evidence`. ARC records the framework and project revisions, comparison and evidence. A failed verdict exits with status 1. Measurement alone never authorizes promotion.

Use `arc_lab.reviewed_files.load(directory, pins)` for small additional inputs with reviewed SHA-256 digests. It verifies direct children up to 64 KiB each.

## Continuous campaigns

For an automated campaign create a controller-owned `AcceptedTip(directory, source, start)` from `arc_lab.accepted_tip`. Construct `arc_lab.research.Research(store, remote, repository, grade, delegate_paths=())` and pass it as `research` to the bounded loop. The optional delegate handles a single conflicting path on the approved list. The controller excludes the project package from worker checkouts.

The trusted callback `grade(store, candidate, main, benchmark)` reads commits from the campaign store, including unpublished integrations. Return a JSON object with a boolean `passed`, checks and, for production proposals, a nonempty `benchmark`. Use the same project grading logic as standalone evaluation. See [synchronization and promotion](research-integration.md). An operator-driven evaluator can use the standalone API without starting a campaign.
