# Onboard a Kubernetes research campaign

Start here when adding a product to the shared controller. The controller owns scheduling, accounting and Git publication. Each product owns its research policy and evaluator. Keep the campaign paused until its owner approves the exact first live trial.

## Rehearse without a product or a subscription

From the root of a clean ARC Git checkout with Git and Python 3.11 or newer, run
`python3 examples/onboard.py`. This [local exercise](../examples/onboard.py)
creates a disposable product, pins its evaluator, grades two commits, reads
both receipts back and removes the temporary state. Expect one `passed` and
one `failed` receipt and an overall exit code of zero.

For a [controller rehearsal](../runner/exploration/README.md), use a Linux
controller environment with `requirements-controller.txt` installed and libpq
pointing to disposable PostgreSQL with permission to create schemas. Confirm
the database is disposable before setting the test flag. From the ARC root run

```sh
ARC_TEST_POSTGRES=1 python3 -m unittest discover -s tests -p test_exploration.py -v
```

Expect all five tests to pass with zero skips. This exercises planning,
rejection, recovery and accepted Git publication against an isolated fixture.
No production credentials, external repositories or real inference are used.

## 1. Identify ownership and freeze existing work

Record the campaign slug, product owner/repository, objective, model and effort, approved editable files, benchmark, acceptance thresholds, safety checks, resource needs, token allowance, outstanding work and rollout owner. Use one writer per repository. Find the actual running launcher and database before migrating. Freeze the old writer, preserve Git objects, LFS payloads, raw measurements, SQLite journals and receipts, and take a consistent backup. Compare local, remote and ledger tips. Record unknown usage and missing Jobs without retrying them.

Use an existing accepted research tip. Create a missing branch only after approval of the transition. This example fails if the remote branch already exists.

```sh
git ls-remote origin refs/heads/main refs/heads/arc/research
git push --force-with-lease=refs/heads/arc/research: origin "$VERIFIED_TIP:refs/heads/arc/research"
```

Preserve the old branch during cutover. Review the exact commit containing the product's [project package](projects.md). Run local registration and evaluation against both a positive control and a bad candidate. Project registration in a local ARC home is independent of the cluster.

## 2. Verify GitHub App access

For a personal workspace, use [New campaign](#repository-selection-in-new-campaign). For an operator-managed product, match the repository name and numeric ID in the controller and management configuration. Verify the App installation belongs to the expected owner and includes that repository. Keep the signing key in management. The controller uses the internal Git service over TLS. Each Git operation uses a short-lived installation token scoped to the repository.

For a reviewed product, check the expected branch tips from the running controller before enabling work.

```bash
arc_controller() {
  kubectl -n "$NS" exec deploy/arc-controller -- python3 -B -m arc_lab.controller "$@"
}
arc_controller preflight "$NAME"
```

Before creation, expect `registered=false` and both remote commits. Check the values against the operator's independent branch inventory.

## 3. Build a protected evaluator

For production, follow the [mounted workspace contract](projects.md#mounted-workspace-v1).
Pin the launcher, transfer and evaluator images together. Select `transport: mounted-v1`
and review [evaluator limits](controller-production.md#candidate-evaluator-resource-controls).
Run preflight on the paused campaign. It builds a planning packet in memory,
checks the current research and main refs, measures the encoded request and
checks the mounted path and byte limits. Results describe the current planning
input only. The controller validates the actual handoff again at dispatch.
Exercise a handoff larger than the inline limit, tamper rejection and restoration
of sealed evidence. The subscription probe must pass both exact file checks.

Install the [evaluator network filter](projects.md#mounted-evaluator-isolation)
before reading input. For mounted grading, write the bound record with
`mounted.write` and return only its header to the termination log. Preserve the
output volume through verified collection. Check that a child process cannot
open TCP or UDP sockets. Require denied access to other campaigns' claims.
Record GPU admission, queue and completion evidence separately when applicable.

#### Legacy recovery

For legacy inline recovery only, build from the reviewed package and sealed baseline. Pin the evaluator image by digest. The grade Job uses one base64 argument containing canonical JSON, zlib-compressed for inputs larger than 90,000 bytes. Limit decoded output to 12 MiB and reject trailing data. Its fields are operation, role (grade), package, base, files, paths, changes and criteria on the research director branch. Files is the approved source projection. Paths are reviewed exact files or directory prefixes ending in a slash. Changes maps paths to full UTF-8 text or null for deletion. Pin the matching evaluator and agent versions together. Restrict the accepted grammar and verify the original files against sealed inputs. Do not execute arbitrary worker commands, tests or grader modifications.

Write a JSON object under 3,800 bytes to /dev/termination-log containing operation, role, binding (SHA-256 of uncompressed canonical JSON), verdict and nonempty evidence. Only passed allows publication. Use measured for smoke comparisons. Keep evidence self-contained or persist referenced artifacts independently. The current evaluator has no network or credentials, four CPU cores, 8 GiB RAM and a two-hour deadline. A GPU-dependent project needs a separately reviewed executor before enrollment.

#### Image acceptance

See [the example evaluator](../runner/native/grade-example.py) and [Job renderer](../arc_lab/controller/live_jobs.py). Run the actual image in the isolated evaluation namespace with positive, negative and measurement controls. Save image, baseline, package, Job UID, input digest and results. Do not substitute a synthetic evaluator for a product.

## 4. Bind policy and create paused

Add a reviewed entry to the deployment values under campaigns. The following example illustrates the shape only. Replace every example value, including the digest and both Git pins. Supply the product's exact criteria and guidance. Policies reside outside browser control.

```yaml
campaigns:
  example:
    repository: owner/example
    transport: mounted-v1
    resources: {cpu_milli: 4000, memory_mib: 8192, scratch_mib: 8192, deadline: 7200, gpu_count: 0}
    package: "<reviewed 40-character product SHA>"
    base: "<verified 40-character research SHA>"
    evaluator: "registry.lab/arc/evaluator@sha256:<64 hexadecimal digits>"
    paths: [src/lookup.py, experiments/]
    timeout: 300
    overlap_evaluation: false
    guidance: "Limit changes to the reviewed lookup implementation."
    criteria: {}
    objective: "Improve exact lookup throughput while preserving results"
    model: gpt-6.3-astra
    effort: medium
    worker_effort: low
    budget: 160000
    reserve: 80000
```

Budget is a cumulative ceiling, including imported spend. Reserve is a per-turn admission allowance. Allow two turns per trial. The CLI reports usage after each call, so a single call can overrun a reservation. ARC records the actual charge once and processes the verified result. Exhaustion stops new paid turns. A completed worker patch can still be graded. Once running, the campaign reserves turns separately. A final review can use a single remaining turn. See [concurrent investigations](research-director.md#concurrent-investigations). Do not reuse a repair grant as a general allowance.

The reviewed model applies to both roles and must match the campaign configuration. The mastermind uses `effort`. Workers inherit it unless the policy includes `worker_effort`. Codex calls light reasoning `low`. Changing either effort changes the approval binding. For existing campaigns, pause and drain first, deploy the matching controller and subscription images, update the reviewed policy and use Configure to match the model. Preserve the objective, resource settings and budget. Verify preflight and obtain separate approval before resuming.

See [Model analytics](model-analytics.md) for comparisons across settings.

For a new campaign, choose New campaign, subscription mode and the matching package, objective, model, trial count and approved budget. For a migration, use the [frozen history import procedure](controller-staging.md#rehearse-an-import) on a disposable copy first. Import once into the stopped destination. Verify the report and all evidence hashes before starting the controller. Keep original pins until reviewed. To replace a token limit, pause the campaign, let active work finish and use **Change budget**. Enter the new total including tokens already used. Saving replaces the old allowance and keeps existing approval. It leaves the campaign paused. The total must cover spent and reserved tokens. Missing receipts still require reconciliation.

Every campaign includes PostgreSQL knowledge. Before the first run or after a frozen history migration, [preview historical leads](projects.md#importing-historical-knowledge-once) while paused. This step is only for pre-existing evidence.

If an imported campaign uses an earlier package, review the new package and evaluator controls, record the evidence digest and bind the approved package while paused. Binding invalidates prior start approval and preserves the import report.

```bash
arc_controller bind-package "$NAME" --revision "$REVISION" --package "$PACKAGE_SHA" \
  --evidence "$EVIDENCE_SHA256"
```

Run preflight again. Each historical finding requires independent evidence. An operator may record one resolved import finding with the exact current revision, original source digest, finding text, and evidence digest. Save the evidence outside the pod.

```bash
arc_controller review-import "$NAME" --revision "$REVISION" --source "$SOURCE" \
  --finding "$FINDING" --evidence "$EVIDENCE_SHA256"
arc_controller preflight "$NAME"
```

This does not amend budgets, waive unknowns, or authorize inference. Stop on any mismatch, outstanding submission, ambiguous usage, exhausted ceiling or missing login. Keep a record of the review. Never clear blockers using raw SQL.

## 5. First live run and rollback

1. Verify one active writer, matching controller release, healthy database and off-node backup, subscription login, enforced admission, isolated network, image pins, Git refs, policy digest and effective allowance. Confirm no old scheduler is running. Run the [release checklist](controller-validation.md).
2. Obtain explicit first-run approval per campaign with the exact import report, objective, model, evaluator, branch and allowance. Use Approve and start only after approval. Creating, configuring or deploying a campaign never authorizes a run.
3. Watch the mastermind, worker and evaluation Jobs. Verify that the operation received one charge per provider turn. Compare evidence against the expected candidate. Confirm main stayed unchanged and the research branch advanced only on a passing verdict. Each new planning cycle fetches main and the research tip. The current controller supplies a scoped diff to the planner for adaptation or deferral.
4. Verify the campaign pauses at its trial limit. Review actual spend and Git state before authorizing more trials. Product promotion is a separate [human-reviewed workflow](research-integration.md).
5. On ambiguity, pause and drain. Preserve the namespace, original Job and pod IDs, turn journal, database, source and Git refs. Do not replay a turn, infer a missing receipt, resubmit missing work, or reset a ref. Reconcile evidence before resuming. Roll back the image digest only with a compatible database and one active writer. Restore a backup in isolation first.

Hand off the product and framework pins, repository ID, policy digest, branch tips, preflight result, test receipts, approvals, unresolved items, backup location and rollback owner. Report what ran and what remains paused.

## Repository selection in New campaign

From New campaign, open Choose repositories on GitHub. Install the App on the personal account recorded in Accounts. Select all repositories or a subset. To start a new project, use Create on GitHub and include it in the installation.

Leave the wizard open. It checks every four seconds while waiting for repositories and checks on return from GitHub. The picker includes available personal repositories and configured products. Archived and disabled repositories are excluded. Personal repositories may have multiple campaigns. Only one writer can run at a time. The wizard preserves unsaved edits.

ARC verifies the repository identity and default branch on submission. An empty repository can be attached. Campaigns start paused. In personal workspaces with portable checks, select Configure and supply your grading rules. Start authorizes the campaign within its saved budget and publishes passing candidates through the management publisher. Research opens the graph. Pause stops new work and drains the current operation.

### Starting with an empty repository

For a personal campaign attached before the first commit, ARC uses a deterministic empty Git revision as both package and base. ARC reconstructs this empty commit locally. The evaluator must accept an empty input tree and allow new files in the approved paths. The first accepted change creates `arc/research` with a lease that requires the branch to be absent. No placeholder is pushed to main. If someone initializes the repository first, review the new branch and update the binding before continuing.

### Automatic personal execution policies

The controller derives the policy from the verified GitHub selection and saved campaign fields. This applies to existing personal campaigns as well. No new wizard inputs are needed. Creation and edits record the policy digest. Start and Resume each bind the effective policy, including the pinned evaluator and runtime image. Saving changes leaves the campaign paused. A queued start becomes invalid if its binding changes.

The default branch provides the starting revision. Accepted work goes to `arc/research`. The default scope `["**"]` includes editable text files and new files within ARC's existing path and size limits. Hidden paths, symlinks and executables are excluded. An evaluator binding may narrow that scope. Defaults are medium director effort, low worker effort, 300 seconds per turn and an 80,000 token reservation per role. Personal checks reserve half the remaining allowance per role up to 80,000, and scale down the timeout. The minimum is 16,000 per role, or 32,000 for a trial. These are admission estimates. The provider returns actual usage after each turn. An overrun stops further work. Operator-managed evaluators retain their configured reservation. CPU evaluator limits default to four cores, 8 GiB each of memory and scratch, one concurrent evaluation and a two-hour deadline.

When the fleet enables portable checks, the controller binds the verified GitHub repository to a shared offline evaluator. Configure accepts a checks array of 1–32 objects within 8 KiB. Each has a relative path, test and nonempty string value. Supported tests are contains, excludes, equals and json-equals. All specified files must exist in the candidate and every check must pass. A null checks value clears the evaluator. The checks describe observable file contents. Use a separately reviewed evaluator for code execution or benchmarking. Keep protected inputs out of these visible rules.

A budgeted run retries at most two consecutively failed turns with verified charges. Unknown charges hold the subscription slot. Terminal infrastructure failures during grading have two retries in fresh isolated workspaces. Failed grades remain research evidence. ARC retires disposable scratch volumes after verifying archived receipts and checking no live pods use them. An uncertain publication is reconciled against the exact commit and original repository lease. Unexpected changes to arc/research stop the operation. Production promotion remains a separate decision.

 The campaign API accepts no client-selected image, branch, policy or path override. Existing manually reviewed policies continue to use their pinned configuration.

## Agent environment

Use **Secrets** to save a workspace variable. The dashboard never displays a
saved value again. In **New campaign** or **Configure**, open **Agent environment**
to select keys and optionally allow up to eight public HTTPS hosts. Enter exact
DNS names without paths or ports. Set both independently. No keys or hosts are
granted by default. Existing campaigns keep their grants when paused.

Both research roles and programs they launch can read every selected value.
Treat granting a key as sharing it with the repository, its dependencies and the
model. An agent can send it to any allowed service or encode it in output.
Literal disclosure checks are best effort. Use narrowly scoped, expendable keys.
Keep values out of prompts, chat, Git and evaluator configuration. Chat,
evaluators and login jobs receive no grants.

Use a proxy-aware HTTPS client. Only CONNECT to port 443 is supported.
The managed proxy checks the host and the workspace proxy verifies a short-lived
signed host list and rejects private addresses. Clients that ignore the proxy
cannot connect directly. No headers are added by ARC.

To revoke access, pause and let active work drain, then deselect the key or
remove the host in Configure. Remove a key from all campaigns before replacing
or deleting it. Select it again after replacement. For immediate containment
revoke the credential at its provider. ARC cannot retrieve copies already read.

### Operator rollout

Deploy the bootstrap role and admission policy before the provisioner. Wait
for each active controller namespace to receive the immutable arc-env-v1 Secret.
It contains independent random 32-byte hex strings in secret and egress.
Provision the same shape separately for the owner. The provider receives only
egress. Keep this Secret with the workspace for the life of its encrypted data.
Enable agentSecrets only with matching controller and subscription images and
the mounted turn API. Run schema migration before use. To roll back, pause and
drain affected campaigns and remove grants before reverting the runtime.
Preserve the keys and database together.
