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

## 2. Provision a dedicated product key

Every new subscription campaign needs its own repository deploy key. Obtain authorization for persistent repository write access. A GitHub write deploy key can write any unprotected branch in that repository. Protect main on GitHub. Do not give the controller your personal SSH agent, a general GitHub token or a key to the ARC framework. Only the controller mounts keys.

On a trusted operator machine with kubectl, gh and a previously verified GitHub SSH host key, set NAME, REPO and NS to the approved campaign slug, owner/repo and controller namespace. Check the current cluster and repository first. Generate the key once. Stop if the Secret already exists. Never commit the key or put secret values in Helm.

```bash
set -euo pipefail
umask 077
kubectl config current-context
gh repo view "$REPO" --json nameWithOwner
secret="arc-repo-$NAME"
test -z "$(kubectl -n "$NS" get secret "$secret" --ignore-not-found -o name)"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
ssh-keygen -q -t ed25519 -N '' -C "$secret" -f "$tmp/id"
ssh-keygen -F github.com | awk '$2=="ssh-ed25519"{print "github.com",$2,$3}' >"$tmp/known_hosts"
test -s "$tmp/known_hosts"
kubectl -n "$NS" create secret generic "$secret" --from-file="$tmp/id" --from-file="$tmp/id.pub" --from-file="$tmp/known_hosts"
gh api -X POST "repos/$REPO/keys" -f title="$secret" -f key="$(cat "$tmp/id.pub")" -F read_only=false --jq '[.id,.read_only]'
```

If GitHub registration fails, recover only the public key with `kubectl -n "$NS" get secret "$secret" -o 'jsonpath={.data.id\.pub}' | base64 -d`. Record the GitHub key ID for revocation. Verify the published key and write flag with `gh api "repos/$REPO/keys"`. Rotation requires a paused, drained campaign, a new authorized key, verified access and revocation of the previous key.

Add `repositories.<slug>: owner/repo` to the deployment repository's controller values. Merge through GitOps, check the Argo application and verify from the actual controller pod. Never pass a private key to the worker, evaluator or CLI prompt.

```bash
arc_controller() {
  kubectl -n "$NS" exec deploy/arc-controller -- python3 -B -m arc_lab.controller "$@"
}
arc_controller preflight "$NAME"
```

Before creation, expect `registered=false` and both remote commits. Check the values against the operator's independent branch inventory. A mounted-key dashboard indicator alone cannot establish access.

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
    turns: 1
```

Budget is a cumulative ceiling, including imported spend. Reserve is a per-turn admission allowance. Allow two turns per trial. The CLI reports usage after each call, so a single call can overrun a reservation. ARC records the charge and blocks further work. The first trial should be bounded to one cycle. Do not reuse a repair grant as a general allowance.

The reviewed model applies to both roles and must match the campaign configuration. The mastermind uses `effort`. Workers inherit it unless the policy includes `worker_effort`. Codex calls light reasoning `low`. Changing either effort changes the approval binding. For existing campaigns, pause and drain first, deploy the matching controller and subscription images, update the reviewed policy and use Configure to match the model. Preserve the objective, turns, resource settings and budget. Verify preflight and obtain separate approval before resuming.

See [Model analytics](model-analytics.md) for comparisons across settings.

For a new campaign, choose New campaign, subscription mode and the matching package, objective, model, trial count and approved budget. For a migration, use the [frozen history import procedure](controller-staging.md#rehearse-an-import) on a disposable copy first. Import once into the stopped destination. Verify the report and all evidence hashes before starting the controller. Keep original pins until reviewed. Never create a duplicate campaign to bypass historical limits.

If an imported campaign uses an earlier package, review the new package and evaluator controls, record the evidence digest and bind the approved package while paused. Binding invalidates prior start approval and preserves the import report.

```bash
arc_controller bind-package "$NAME" --revision "$REVISION" --package "$PACKAGE_SHA" \
  --evidence "$EVIDENCE_SHA256" --reason "$REASON"
```

Run preflight again. Each historical finding requires independent evidence. An operator may record one resolved import finding with the exact current revision, original source digest, finding text, evidence digest and reason. Save the evidence outside the pod.

```bash
arc_controller review-import "$NAME" --revision "$REVISION" --source "$SOURCE" \
  --finding "$FINDING" --evidence "$EVIDENCE_SHA256" --reason "$REASON"
arc_controller preflight "$NAME"
```

This does not amend budgets, waive unknowns, or authorize inference. Stop on any mismatch, outstanding submission, ambiguous usage, exhausted ceiling or missing login. Keep a record of the review. Never clear blockers using raw SQL.

## 5. First live run and rollback

1. Verify one active writer, matching controller release, healthy database and off-node backup, subscription login, enforced admission, isolated network, image pins, Git refs, policy digest and effective allowance. Confirm no old scheduler is running. Run the [release checklist](controller-validation.md).
2. Obtain explicit first-run approval per campaign with the exact import report, objective, model, evaluator, branch and allowance. Use Approve and start only after approval. Creating, configuring or deploying a campaign never authorizes a run.
3. Watch the mastermind, worker and evaluation Jobs. Verify that the operation received one charge per provider turn. Compare evidence against the expected candidate. Confirm main stayed unchanged and the research branch advanced only on a passing verdict. Each new planning cycle fetches main and the research tip. The current controller supplies a scoped diff to the planner for adaptation or deferral.
4. Verify the campaign pauses at its trial limit. Review actual spend and Git state before authorizing more trials. Product promotion is a separate [human-reviewed workflow](research-integration.md).
5. On ambiguity, pause and drain. Preserve the namespace, original Job and pod IDs, turn journal, database, source and Git refs. Do not replay a turn, infer a missing receipt, resubmit missing work, or reset a ref. Reconcile evidence before resuming. Roll back the image digest only with a compatible database and one active writer. Restore a backup in isolation first.

Hand off the product and framework pins, key ID, policy digest, branch tips, preflight result, test receipts, approvals, unresolved items, backup location and rollback owner. Report what ran and what remains paused.

## Repository selection in New campaign

The picker lists campaign names with an enrolled repository and all three mounted Git files in this controller. Existing campaigns and their repositories are excluded. The controller checks registration again on submission. Synthetic rehearsals retain manual input.

Create on GitHub opens a separate tab. For a new project, add an initial commit and prepare the reviewed project package before enrollment. If the operator sets ARC_GITHUB_APP_SLUG, Grant GitHub access opens the installation page. Select only the intended repositories. Return to the open draft after enrollment. The picker refreshes with the dashboard.

App installation alone does not enroll a campaign. The existing operator enrollment and launch checks still apply. Never put the shared App key in a campaign or tenant. The management scope helper expects a verified account binding, a fresh installation lookup and an independent authorization check for the operation. It has no public endpoint. On routed stacks, Connect GitHub opens the trusted link service. Verify the same account again after changing selected repositories. The last observed list is informational. The controller checks enrollment on submission.

The source worker accepts only fresh profile projections with active routes and a GitHub identity verified in the last day. It creates the personal branch at a pinned release once. The owner has no personal projection. It never grants collaborator access or adopts existing refs. A pending or review record requires inspection of the remote before retry. Keep campaign publication separate. The trusted publication helper requires a fresh, independent approval reader and an exclusive product reservation. No live scheduler uses that helper yet.
