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
database server. The seven synthetic receipts carry three test units each.
These are ledger fixtures. They provide no estimate of model use, cost,
cluster resource consumption or autonomous research effectiveness.

## Staging dashboard bootstrap

Build from the ARC root with `podman build -f Containerfile.synthetic -t arc-exploration .`.
Pin the resulting image by digest as the **first initContainer** in the
single-replica Recreate deployment in namespace `arc-synthetic`. Keep the
usual controller image and serve command for the main container. Do not
start a migration Job, server or second leader before bootstrap. The init
process needs no Kubernetes API, external Git, inference or product mounts.

Use the same non-root security context as the staging controller and mount a
writable emptyDir on /tmp for Git and the CPU workload. With a read-only
root filesystem this mount is required. Suggested pod spec fragment
(replace IMAGE with the pinned staging image):

```yaml
volumes:
  - name: demo-tmp
    emptyDir: {sizeLimit: 128Mi}
initContainers:
  - name: exploration-bootstrap
    image: IMAGE
    command: ["python3", "-B", "-m", "runner.exploration.bootstrap"]
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities: {drop: [ALL]}
    volumeMounts:
      - {name: demo-tmp, mountPath: /tmp}
    env:
      - name: POD_NAMESPACE
        valueFrom:
          fieldRef: {fieldPath: metadata.namespace}
      - {name: ARC_FIXTURES, value: "1"}
      - {name: PGHOST, value: synthetic-state-rw}
      - {name: PGDATABASE, value: synthetic}
      - {name: PGUSER, value: synthetic}
      - name: PGPASSWORD
        valueFrom:
          secretKeyRef: {name: synthetic-state-app, key: password}
```

Optionally set ARC_RELEASE to the build revision. Leave ARC_SUBSCRIPTION_IMAGE
unset and ARC_GIT_PROJECTS and ARC_REPOSITORIES empty JSON objects or unset.
Use only the dedicated fresh CNPG database owned by the synthetic role.
The bootstrap refuses a held leader lock or an unfamiliar populated database.
It never drops or resets a schema. Migration, three turns, evidence, receipts
and the dashboard result commit together. On interruption PostgreSQL rolls
back and the next init retries the bounded offline work from scratch. Git is
temporary. The graph retains implementation snapshots and the accepted SHA.
Transaction timestamps may coincide across the three turns.

The demo exercises the subscription controller path using local OfflineJobs.
The dashboard will show subscription mode with no registered key. Expect
`exploration-demo` paused and completed, no approval, 21 synthetic units
spent out of 21 including the final review, two evaluations and one acceptance. Leave it paused.

For a coordinated staging restart check, first capture the acceptance SHA,
operation IDs, usage and graph counts. After the operator recreates the pod
against the same database, check the init log for
`exploration-demo: already complete` and compare the same values. A server
process restart alone does not rerun init containers. For a mid-bootstrap
interruption test use a separate fresh staging instance.

Local regression checks require a disposable Unix-socket PostgreSQL server
with permission to create temporary test databases. Only randomly named
databases created by this test are removed.

```sh
ARC_DEMO_TEST_SOCKET=/path/to/disposable/socket PGUSER=postgres \
  python -B -m unittest -v runner.exploration.test_bootstrap
```

## Adaptive lookup rehearsal

The mounted tests use the separate sealed `lookup.txt` fixture. With the
controller requirements installed and libpq configured for a disposable
database, run from the repository root.

```sh
python3 -m unittest discover -s tests -p test_evolution.py -v
ARC_TEST_POSTGRES=1 python3 -m unittest discover -s tests -p test_mounted.py -k adaptive -v
```

The tests use a temporary Git repository and scripted agent turns. They
exercise the MCP handlers, PostgreSQL ledger, workspace handoffs and example
evaluator. Expect one diagnostic, a new primary review only on nomination,
and publication to the research branch only for the indexed implementation.
They simulate losing the Job response and a disconnect after collection.
The Job transport is a test double. This does not establish Kubernetes image
admission, socket isolation or permission to run a live campaign.
