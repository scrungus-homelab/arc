# Test a branch on the deployed ARC cluster

For live tests requiring the dashboard, GitHub or a paired subscription, use a [registered test workspace](../deploy/README.md#test-a-runtime-on-one-registered-workspace). Use the isolated procedure below for fresh-state tests. Prepare it while the fleet has no active workspace pin. Keep fast unit tests, scripted replays and synthetic provider checks offline. A local adapter changes the CLI, file paths, credentials, Git, scheduler or transport. Record those differences for any historical comparison.

## What this provisions

The [fleet](../deploy/fleet/templates/applications.yaml) uses a common chart with an optional runtime pin for one registered test workspace. The [generator](../provisioner/writer.py) supplies identity, TLS generation and operating mode. Choosing a product branch changes the research input. To test the framework itself, build the candidate controller, subscription, transfer and evaluator images together.

The preview uses the deployed personal stack settings and the [stack chart](../deploy/stack). It has fresh controller, inference and evaluation namespaces, database, profile volume, TLS keys, environment keys and namespace-scoped admission bindings. The two Deployments have distinct names so fleet inventory and rollout checks continue to cover exactly the managed installations. Services, selectors, scheduler permissions, tool transport and image checks retain their production contracts.

The preview is operator-only. It has no shared router binding, owner projects, GitHub App grants, alert delivery, paired account or active campaigns. The normal [router](../router/config.go) requires unique subjects. Keep the existing account route and production credentials intact. The preview uses a reserved invalid origin and installs its own immutable credentials once. No Argo reconciliation or automatic renewal runs for it. A login status probe may run at startup. This does not authorise inference.

## Prepare an immutable candidate

Use a trusted operator checkout, rootless Podman, Helm, kubectl, Skopeo, jq, Python with PyYAML and cryptography, and an approved preview build host. Confirm the cluster context and permission to provision temporary resources. Review all code before it reaches this environment. Never run a fork on the fleet release runner. The preview helper assumes trusted charts and bootstrap code. For changes to those, the router, provisioner or identity plane, arrange an isolated infrastructure rehearsal first.

From the ARC checkout on the operator host, fetch the reviewed ref and substitute its full SHA for `CANDIDATE`. Use a clean archive. Keep all state outside the checkout. For a separate build host, transfer just the archive and reviewed helpers. Keep the kubeconfig on the operator host.

```bash
set -euo pipefail
umask 077
git fetch origin main
kubectl config current-context
base=$(kubectl -n argocd get applicationset arc-personal -o jsonpath='{.spec.template.spec.source.targetRevision}')
registry=$(kubectl -n argocd get applicationset arc-personal -o jsonpath='{.spec.template.spec.source.helm.valuesObject.registry}')
rev=$(git rev-parse --verify "$CANDIDATE^{commit}")
git merge-base --is-ancestor origin/main "$rev"
git merge-base --is-ancestor "$base" "$rev"
git diff --exit-code "$base" "$rev" -- deploy provisioner router
git diff --exit-code "$base" -- deploy/stack provisioner
mkdir -p "$HOME/.local/state/arc-previews"
state=$(mktemp -d "$HOME/.local/state/arc-previews/run.XXXXXXXX")
mkdir "$state/src"
git archive "$rev" | (umask 022 && tar -xf - -C "$state/src")
builder=$PWD/tools/build_preview.sh
(cd "$state" && bash "$builder" "$rev" "$registry")
python3 tools/preview.py "$state" --base "$base"
```

The last command verifies four registry digests and revision labels, renders and validates scope, and checks namespace admission without persisting resources. The builder publishes preview tags only. It runs helper checksums and an isolated shell smoke test. Retain the image pins, CLI version and commit for the run. A release label alone cannot establish provenance. Build from the reviewed archive.

## Provision and check

```bash
python3 tools/preview.py "$state" --base "$base" --create
python3 tools/preview.py "$state" --check
stack=$(jq -er .stack "$state/preview.json")
ns=arc-$stack-controller
kubectl -n "$ns" get pods
kubectl get validatingadmissionpolicies -l "arc.io/preview=$stack"
```

Creation uses fresh random names and create-only operations. It saves the reservation to `preview.json` before writing resources, performs server admission inside the new namespaces, then starts the database and workloads. If creation fails, inspect the saved reservation and inventory before cleanup. Never overwrite the record or adopt an existing namespace. Keep the private state path in the operator handoff.

Expect two ready Deployments, a ready database, correct runtime pins, an authenticated dashboard response, denial without the preview credential, and zero campaign, work and usage rows on first creation. The check reads status inside the preview controller. It does not print credentials. Check that all existing fleet applications, desired revisions, deployment generations and ready replicas are unchanged.

For an admission rehearsal, submit the running controller's own job shapes using server dry runs only. The scheduler is the approved creator. Run this from the verified state directory with the operator's impersonation permission.

```bash
set -euo pipefail
stack=$(jq -er .stack preview.json)
[[ "$stack" =~ ^u[0-9a-f]{19}$ ]]
ns=arc-$stack-controller
for role in mastermind worker grade; do
    space=inference
    if [[ $role = grade ]]; then space=evaluation; fi
    kubectl -n "$ns" exec -i deploy/arc-preview-controller -- python3 -B - "$role" <<'PY' | kubectl -n "arc-$stack-$space" --as="system:serviceaccount:$ns:arc-scheduler" create --dry-run=server -f -
import json, os, secrets, sys, uuid
from arc_lab.controller.live_jobs import template
role = sys.argv[1]
image = os.environ["ARC_CHECKS_IMAGE" if role == "grade" else "ARC_SUBSCRIPTION_IMAGE"]
print(json.dumps(template(image, dict(role=role, operation=str(uuid.uuid4()), timeout=600),
                          dict(workspace=str(uuid.uuid4()), manifest=secrets.token_hex(32)))))
PY
done
```

## Before live work

1. Identify what the test requires. For interactive or Git-backed testing, arrange a dedicated test identity with a supported router and Git bridge binding, an isolated synthetic repository and a separately paired test subscription. The bootstrap here provides none of those. Registering a normal account alone produces a fleet-managed workspace. Coordinate the preview binding with the operator before relying on the shared dashboard or Git. Never inject an owner session, bypass Git authorisation or reuse an existing product writer.
2. Follow [campaign onboarding](campaign-onboarding.md). Verify the workspace has the expected approved synthetic repository, checks, package, slot count, model and source revisions. Keep the campaign paused. Verify normal and full repository reads for every fixture file from each role, then verify that local shell and MCP agree on the revision. Test the CLI and its companion tool host together with a loopback response fixture. Verify the evaluator against positive and negative controls.
3. For a matched comparison, record both CLI builds, effective settings, platform, model, effort, caches and workload hashes. Compare matching environments or explicitly isolate the version difference. Reconcile usage by run, role, operation, thread and turn. Keep unknown usage reserved. Test the budget stop before relying on it. Obtain separate approval before live inference or a benchmark. A healthy preview alone establishes no performance result.

## Investigate a run

For an authorised reproduction, start [workspace debug mode](debug.md) before dispatch. Confirm the preview is dedicated to the investigation and wait for recorder readiness. Save the candidate revision, controller receipts and private archive location together. Stop recording after the run and inspect gaps before drawing conclusions.

## Retire the preview

Keep the preview only through the test and evidence review. Set a cleanup owner and review time in the private handoff. There is no automatic deletion. Pause and drain work, reconcile all receipts and preserve required evidence first. Stop if the context, stack ID, release, ownership labels, namespace inventory or outstanding operations disagree. Inventory the three namespaces and three policy pairs with the exact label from the reservation.

```bash
kubectl get namespace,validatingadmissionpolicy,validatingadmissionpolicybinding -l "arc.io/preview=$stack"
```

After verifying ownership and authorisation to discard the state, delete just those three named namespaces. Wait for termination before removing their named admission bindings and policies. Verify no matching resources or orphaned volumes remain. Retire preview tags and private build state under the site's retention policy. Never delete a shared digest, production claim, personal reservation or fleet application.
