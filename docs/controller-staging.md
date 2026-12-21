# Historical controller staging guide

This describes the retired staging installation. For the current deployment see [production operations](controller-production.md) and [onboarding](campaign-onboarding.md).

This release supports PostgreSQL history imports, browser controls, native sandbox rehearsals and synthetic CPU Jobs. The controller blocks live dispatch. A trial in fixture mode checks a fixed CPU lookup and uses one synthetic unit. It does not run a model, modify source or advance a Git branch.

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

Open [arc.lab](https://arc.lab/) on the private tailnet. The dashboard and API share one HTTPS origin on port 443. Traefik terminates TLS, checks the client source against the tailnet range and forwards requests to the controller Service. The controller only accepts browser writes from the exact HTTPS origin. Every admitted tailnet client can operate staging. Forwarded headers confer no access. Do not expose this installation publicly.

### How new revisions reach Kubernetes

Both ARC and the homelab repository use `main`. The Argo CD application `arc-staging` tracks the homelab repository. Its name indicates the current validation stage. The dashboard hostname remains `arc.lab`.

1. Test the chosen ARC commit on Linux. Build `Containerfile.controller` from a clean checkout and publish the image to the private registry. Record the immutable digest.
2. Update `release` and `controllerImage` together in `helm/arc-controller/staging-native.yaml` in the homelab repository. The sandbox image has a separate pin. Validate the rendered chart and review the diff.
3. Merge the infrastructure change into homelab `main`. Argo CD automatically reconciles that revision. An ARC source merge alone does not build, publish or select the image.
4. Check the application's sync and health, the running controller image digest and the dashboard release. Verify that active Jobs keep their original identities, completed receipts settle once and paused campaigns stay paused. Use the previous compatible release and image digest together for rollback.

The scheduler runs one replica. The current release only dispatches synthetic trials. Changing the controller image cannot approve a campaign, change a project pin or migrate a legacy launcher.

The dashboard hides completed rehearsals by default. Select **Show completed rehearsals** to inspect their receipts. Choose the fixture model `native-sandbox` to run one offline mastermind Job followed by a worker Job and the CPU evaluation. The commands are fixed and consume no subscription. An ordinary fixture runs just the CPU lookup. The native image contains the pinned Linux Codex binaries, has no login volume or egress and checks all executable digests. The controller records agent Job and pod UIDs, prevents simultaneous use of the execution slot and preserves unknown delivery for reconciliation. Pausing or stopping drains any submitted step and cancels unstarted steps.

A fixture needs a unique synthetic repository, objective, model label, trial limit, budget and approval. The dashboard records reasons and stale revisions. A paused reservation cannot launch new work. A submitted Job drains and settles its original receipt. Inspect the recent trial link for the operation ID, Job UID and specification digest.

The subscription probe runs only in a trusted isolated runtime with a pinned CLI, dedicated profile and no API key. A detected session still needs a separately approved test of renewal and usage settlement. The controller rejects live starts regardless of probe status in this version.

## Limitations

The deployed controller schedules synthetic work only. Subscription execution and product trials have separate tests. The staging controller has no permission to create Jobs in the enrollment namespace. The subscription journal in `arc_lab/controller/session.py` requires a trusted caller with a committed reservation, a pinned runtime and a private persistent volume. It excludes concurrent access, verifies login and sandbox status, records intent before invoking the CLI and recovers matching completed results without another request. The journal tests use a mocked provider. The live smoke used an operator-launched pod.

Do not enable production dispatch until renewal, restricted provider egress, admission for the credential-bearing template, controller settlement of subscription receipts, continuous project orchestration, Git reconciliation and the [remaining release gates](controller-validation.md) are verified. Imported package pins remain frozen until explicitly reviewed. No production writer or recovery data was retired.

## Rehearsal results

Argo CD synchronized the staging controller and private dashboard. Release `0cfd5ec` replaced `9dcc952` with a synthetic CPU evaluation and a native sandbox trial outstanding. The original operation IDs were preserved across four settled trials with eight distinct Jobs. Both imported campaign records stayed unchanged. A separate server admission test rejected changes to the image, command, role, token mount, secret volume, environment, capabilities and retries.

Browser tests verified campaign creation, a confirmed budget change, pause, resume, stop, reload and cross-origin rejection. After switching to shared HTTPS, the dashboard and API returned HTTP 200 on port 443 without a redirect. A LAN request with a forged forwarded client address and a browser write from the obsolete origin were denied. A workstation with an earlier negative DNS cache needed explicit address resolution during verification. The private DNS server returned the correct tailnet address.

An off-node copy of the logical backup was restored into isolated PostgreSQL. Both frozen-source imports verified again and all 572 stored artifacts matched their digests. The restored operation and campaign snapshot matched the original. The prior controller read the restored state with no eligible work. Independent Git bundles contained the framework, product package and research commits. Git LFS payloads are outside the bundles. This rehearsal did not reboot the shared host or perform a production rollback.

The registered projects ran against one ARC checkout. JEV passed the offline build, ingest, lookup and field checks and rejected an intentional compile failure. Dendrite compared its accepted baseline against itself on CPU and CUDA in Kubernetes, including a fresh comparison with Job UID and pod validation. Both controls had zero deltas. An isolated synthetic Dendrite trial exercised the planner, a constrained patch, rejection of smoke evidence and subsequent replanning. These diagnostic runs do not resolve historic missing receipts or approve either project for live work.

An earlier disposable Kubernetes staging run exercised a controller replacement with two synthetic campaigns in progress. The successor collected both existing Jobs, advanced each campaign once under the new revision and recorded one receipt per operation. A browser test created a synthetic campaign, changed its budget, approved one trial, verified completion across a page reload and observed HTTP 403 for a cross-origin mutation.

The offline history import was repeated against PostgreSQL and a logical backup restored into an independent database on the same machine. The re-import checked source digests, indexed history and usage. This exercise does not demonstrate recovery from loss of the node.

A dedicated subscription profile survived replacement of the enrollment pod. The fixed synthetic text request completed with a nonzero usage receipt and unchanged campaign ledgers. The isolated workspace contained no project and project instruction discovery was disabled for that request. The initial restricted pod denied nested namespace creation and lacked the code-mode helper. The follow-up tests below used a different pod specification.

### Offline Kubernetes sandbox probe

Run `runner/probe-codex-kubernetes /path/to/linux-codex-package` from a Linux operator host. Check the active kubectl context first. The package needs `bin/codex`, `bin/codex-code-mode-host` and `codex-resources/bwrap` for the target architecture. Use trusted binaries. This creates a disposable namespace with a deny-all NetworkPolicy and requests namespace deletion on exit. It requires a cluster that enforces NetworkPolicy, supports pod user namespaces and permits the container exceptions below. Keep the normal job namespace restricted.

The Job has zero retries and a three-minute deadline. The init container checks all three executable digests before allowing startup. A negative test with a substituted code-mode helper failed at that check. The sandbox container mounts them read-only, creates a synthetic profile and runs a fixed command with `codex sandbox`. The probe checks nested procfs, workspace writes, denial of profile reads and writes, UID, effective capabilities, no-new-privileges and an active seccomp filter inside the command. It uses no subscription, campaign state, host mounts or Kubernetes service account token.

The following combination passed on the staging node with Codex CLI 0.173.0.

- Set `hostUsers: false` and `procMount: Unmasked`. With the default mask, the nested procfs mount failed.
- Set the sandbox container's seccomp profile to `Unconfined`. RuntimeDefault blocked creation of the nested user namespace.
- Set the sandbox container's AppArmor profile to `Unconfined` and install Bubblewrap at `/usr/bin/bwrap`. The default container profile denied mount propagation. Running the same binary from a temporary directory failed at UID mapping. At the installed path the node applied its Bubblewrap policy and the command reported `bwrap//&unpriv_bwrap (enforce)`.
- Keep UID 65532, a read-only root filesystem, all capabilities dropped and privilege escalation disabled.

These exceptions relax protection for the outer CLI process. The inner command's filter and AppArmor label describe only that command. This probe does not establish full credential isolation or exercise model-driven tool calls. Keep live inference disabled pending review of the runtime and a separately approved end-to-end test.

### Subscription tool smoke evidence

One separately approved synthetic turn ran in a disposable pod with the dedicated subscription volume. The operator temporarily relaxed Pod Security admission for the dedicated enrollment namespace during pod creation and restored restricted admission immediately afterward. This changed the entire namespace's admission setting for that interval. The pod ran without privileged mode. Do not automate this exception. Production needs a dedicated agent namespace with admission checks for the exact workload.

The CLI ran one shell command to read a fresh 128-bit challenge from the workspace. The command exited successfully and its output and final answer matched. The receipt reported 22,354 input tokens including 11,132 cached tokens, plus 64 output tokens. The before and after campaign snapshots matched on spend, budgets, desired states and unknown usage counts. The subscription status check passed again and the test pod was removed. This was an operator-run test. Automated controller dispatch, profile renewal, operation-bound settlement after restart and project execution remain open.

To check a saved smoke result offline, run `python3 -m arc_lab.controller.tool_smoke PRIVATE_DIRECTORY` from the ARC root. Supply private files named `events` (Codex JSONL), `exit` (the CLI exit code) and `challenge` (32 lowercase hex digits). The verifier expects the observed Bash invocation of `cat /work/challenge.txt` and emits only pass status and token totals. A failed tool check can still have billable usage. Missing usage requires reconciliation. Never commit the input files.
