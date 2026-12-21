# Controller staging guide

This release supports PostgreSQL history imports, operator controls and synthetic CPU Jobs. Real inference is blocked. A trial in fixture mode checks a fixed CPU lookup and uses one synthetic unit. It does not run a model, modify source or advance a Git branch.

## Prepare a disposable database

Use a dedicated empty PostgreSQL database and the standard libpq environment. Keep the credentials outside the repository. Install the dependencies into a virtual environment with Python 3.11 or later. Run from a Git checkout.

```sh
python3 -m pip install -r requirements-controller.txt
python3 -m arc_lab.controller migrate
ARC_TEST_POSTGRES=1 python3 -m unittest discover -s tests -p test_controller.py -v
```

Integration tests create isolated schemas and drop only those schemas. Local experiments retain their existing SQLite path.

## Rehearse an import

Freeze the source writer. Make a consistent, access-controlled copy of the campaign directory including the original SQLite databases, their evidence and required side files. Checkpoint copies with WAL state before importing them. Never omit a nonempty journal. Preserve the original backup separately. Keep the importer away from production Git write credentials and provider access.

Review the project's `.arc/import_history.py` at the selected revision. It runs as trusted code. It supplies a `collect(inventory)` function, registers the source files, maps usage and identifies blockers. Keep product-specific table interpretation in the project.

```sh
python3 -m arc_lab.controller import-history "$PROJECT_REPO" "$FROZEN_COPY" \
    --revision "$REVIEWED_COMMIT" --repository "$OWNER_REPO"
```

The first run archives each selected source by SHA-256, verifies SQLite integrity, indexes events and usage, then verifies the result before committing a paused campaign. Repeat with identical input to check the archive. A changed binding or digest fails without overwriting state. An identical snapshot cannot reset a campaign. Inspect unreadable paths, missing reports, unknown receipts and out-of-band artifacts independently. Verification covers only the inventoried inputs. A verified import does not authorize starting a campaign.

Test a logical database backup by restoring into a separate empty database with dispatch disabled. Repeat the verification there. Retain the backup and evidence until independent recovery has been proven.

## Staging operator interface

Use the infrastructure repository's staging chart and a loopback-only port forward. Keep ingress disabled. Run this command on the workstation with cluster access.

```sh
kubectl -n arc-staging port-forward svc/arc-controller 18080:8080
```

Open `http://127.0.0.1:18080`. A fixture needs a unique synthetic repository, objective, model label, trial limit, budget and approval. The dashboard records reasons and stale revisions. A paused reservation cannot launch new work. A submitted Job drains and settles its original receipt. Inspect the recent trial link for the operation ID, Job UID and specification digest.

The subscription probe runs only in a trusted isolated runtime with a pinned CLI, dedicated profile and no API key. A detected session still needs a separately approved test of renewal and usage settlement. The controller rejects live starts regardless of probe status in this version.

## Limitations

This is a staging implementation of the [delivery plan](controller-plan.md). The controller does not yet launch autonomous project trials, publish Git changes or provide production authentication. The offline bundle is a rehearsal mechanism for a cluster without an approved image publishing path. Production requires verified images, project adapters, independent backup, a tested private network boundary, approved subscription integration, GPU reconciliation and the [remaining release gates](controller-validation.md).

## Rehearsal results

A disposable Kubernetes staging run exercised a controller replacement with two synthetic campaigns in progress. The successor collected both existing Jobs, advanced each campaign once under the new revision and recorded one receipt per operation. A browser test created a synthetic campaign, changed its budget, approved one trial, verified completion across a page reload and observed HTTP 403 for a cross-origin mutation.

The offline history import was repeated against PostgreSQL and a logical backup restored into an independent database on the same machine. The re-import checked source digests, indexed history and usage. This exercise does not demonstrate recovery from loss of the node.

A dedicated subscription profile survived replacement of the enrollment pod. The fixed synthetic text request completed with a nonzero usage receipt and unchanged campaign ledgers. The isolated workspace contained no project and project instruction discovery was disabled for that request. The runtime denied nested namespace creation for Bubblewrap. The code-mode helper was absent. Tool-enabled inference, credential renewal and execution of project workloads remain unverified.

### Offline Kubernetes sandbox probe

Run `runner/probe-codex-kubernetes /path/to/linux-codex-package` from a Linux operator host. Check the active kubectl context first. The package needs `bin/codex` and `codex-resources/bwrap` for the target architecture. Use trusted binaries. This creates a disposable namespace with a deny-all NetworkPolicy and requests namespace deletion on exit. It requires a cluster that enforces NetworkPolicy, supports pod user namespaces and permits the container exceptions below. Keep the normal job namespace restricted.

The init container receives only the two executables. The sandbox container mounts them read-only, creates a synthetic profile and runs a fixed command with `codex sandbox`. The probe checks nested procfs, workspace writes, denial of profile reads and writes, UID, effective capabilities, no-new-privileges and an active seccomp filter inside the command. It uses no subscription, campaign state, host mounts or Kubernetes service account token.

The following combination passed on the staging node with Codex CLI 0.173.0.

- Set `hostUsers: false` and `procMount: Unmasked`. With the default mask, the nested procfs mount failed.
- Set the sandbox container's seccomp profile to `Unconfined`. RuntimeDefault blocked creation of the nested user namespace.
- Set the sandbox container's AppArmor profile to `Unconfined` and install Bubblewrap at `/usr/bin/bwrap`. The default container profile denied mount propagation. Running the same binary from a temporary directory failed at UID mapping. At the installed path the node applied its Bubblewrap policy and the command reported `bwrap//&unpriv_bwrap (enforce)`.
- Keep UID 65532, a read-only root filesystem, all capabilities dropped and privilege escalation disabled.

These exceptions relax protection for the outer CLI process. The inner command's filter and AppArmor label describe only that command. This probe does not establish full credential isolation or exercise model-driven tool calls. Keep live inference disabled pending review of the runtime and a separately approved end-to-end test.
