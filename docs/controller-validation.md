# Kubernetes controller validation plan

**Status — release checklist.** This is the acceptance checklist for the [delivery plan](controller-plan.md). See [staging evidence](controller-staging.md) for completed checks. A skipped test leaves its gate open.

## Test environments

| Stage | Allowed effects | Evidence required |
| --- | --- | --- |
| Local and CI | Disposable databases, synthetic source, mock inference and local Git remotes | Test logs, migration comparisons and failure traces |
| Staging cluster | Isolated namespace, separate storage, restricted test identities, test registry and throwaway repositories | Rendered manifests, observed Job identities, controller and database records, screenshots and restore report |
| Subscription smoke | Explicitly authorized, bounded synthetic provider call using the in-cluster subscription | Redacted receipt, usage delta, session restart and renewal results |
| Migration rehearsal | Consistent copies of each campaign with live dispatch and remote writes disabled | Per-campaign reconciliation report and unresolved items |
| Live canary | One approved bounded trial for the selected campaign | Approval, operation ledger, evidence hashes, verified ref and measured spend |

Run the existing Linux suite and [quick start](../README.md) before and after framework changes. Add deterministic tests for the new paths. Validate the Helm render, server-side admission and Argo CD diff against staging before syncing. Use a disposable node or a scheduled maintenance window for reboot tests. Do not reboot a shared host as part of ordinary CI.

## Research shell loopback

Run this on Linux with rootless Podman and a locally built `SUBSCRIPTION_IMAGE` from the release being tested. The check uses the image's ARC launcher, CLI and sandbox helpers. It substitutes a synthetic login status and never loads a real profile.

```sh
podman run --rm --pull=never --network=none --read-only --cap-drop=all \
  --security-opt=no-new-privileges --user=65532:65532 --workdir=/work \
  --memory=2g --cpus=2 --pids-limit=256 \
  --tmpfs=/work:rw,nodev,nosuid,size=256m,mode=1777 \
  --tmpfs=/tmp:rw,nodev,nosuid,size=1g,mode=1777 \
  --tmpfs=/profile:rw,nodev,nosuid,size=16m,mode=1777 \
  -e PYTHONPATH=/opt/arc --entrypoint python3 -i "$SUBSCRIPTION_IMAGE" -B - \
  < runner/native/loopback_check.py
```

Require successful preflight and same-command loopback. The shell must fail to reach a listener in the parent namespace and a direct off-host address. The managed proxy must deny unlisted destinations with both empty and restricted host grants.

## Release rehearsal

The decisive test upgrades **one controller while two different campaigns have work outstanding**. Run this with synthetic inference and disposable repositories first. Repeat with both project packages in staging. No live campaign start is implied.

1. Deploy release A. Register two independently pinned packages and enable both test campaigns. Set known budgets and one GPU slot. Save the framework digest, package pins, accepted refs, budget totals and operation IDs.
2. Hold one experiment in a running Job. Hold the other campaign after the native Codex Job persists its response but before the controller records its receipt. Push an upstream product change to a test remote.
3. Deploy release B through Argo CD. Observe the outgoing writer drain or lose ownership. Verify that only one controller can reserve work or publish Git changes, including during forced pod deletion.
4. Release the held results. Verify that B collects the original Job and inference receipt, preserves A's execution specification, and records a single charge and a single outcome for each operation.
5. Verify that each eligible campaign completes its next planning cycle under B without manual launch. Check that the upstream change appears in the planning input, approved evaluator pins are unchanged and no campaign history is reset.
6. Repeat with one campaign paused and the other exhausted. Neither may dispatch. Repeat with an incompatible project package. Only the affected campaign should block.
7. Roll back to the previous compatible release and repeat reconciliation. Compare operation IDs, Git refs, evidence and budget totals with the pre-rollback snapshot.

**Pass** when both eligible campaigns progress on B, outstanding work reconciles under its original identity, and repeated reconciliation creates zero duplicate charges, accepted commits, proposals or experiment submissions. Any uncertain external effect must remain explicitly blocked until reconciled.

## Failure and isolation matrix

| Inject or exercise | Required observation |
| --- | --- |
| Two controllers contend for ownership, then the first loses database connectivity | Only one active writer. The stale instance cannot admit or publish new work. |
| Crash before dispatch, after submission and during result collection | Reconcile by operation ID and immutable input digest. A proven unstarted operation may proceed. Ambiguous delivery blocks replay. |
| Inference response disappears after a possible charge | Preserve the reservation and unknown usage. Stop affected admissions and display a reconciliation action. |
| Subscription expires, renewal fails or provider is unavailable | Expose the failure. No alternate billing path, host fallback, leaked credential or repeated charge. Recover after authorized renewal. |
| Kubernetes Job disappears while the ledger says submitted | Search for the original result and receipt. If unresolved, show a blocker. Never infer success or automatically rerun. |
| Git push succeeds before a crash, or a remote branch diverges | Recover a matching published commit. Stop on an unexpected ref. Never overwrite independent changes. |
| Upstream changes before planning, during grading or while paused | Poll on every planning cycle and resume, reject stale decisions, keep deferred changes visible and prevent unapproved evaluator activation. |
| Worker submits a failing patch or modifies protected inputs | Reject the candidate, preserve evidence and leave the accepted tip unchanged. Verify worker access to controller state and credentials is denied. |
| Concurrent reservations, exact limit, soft-limit overshoot or a scoped waiver | Match legacy admission decisions and role totals. Enforce the effective ceiling and preserve unknowns. Replaying a receipt changes no totals. |
| GPU queue saturates or one project repeatedly fails | Respect configured concurrency and quotas. An eligible CPU campaign continues. Report queue age and failure reasons. |
| Restart database, evict controller, then reboot a disposable node | Restore state and resume eligible work from Kubernetes alone. Verify retained artifacts and no host launcher dependency. |
| Restore onto empty storage using the independent backup | Compare evidence digests, Git object reachability, decisions, budgets and outstanding operations. Reconcile newer external effects before enabling dispatch. |

## Dashboard and network checks

- From an allowed Tailscale device, resolve `arc.lab`, validate the certificate and hostname without bypassing TLS checks, verify HTTPS redirection, and load the dashboard and API.
- From a device outside the allowed network, try DNS and direct ingress access with the correct TLS server name and Host header. Repeat from an unrelated pod and with forged forwarding headers. Require denial of reads and writes. If this cannot be demonstrated, keep the route closed.
- In a browser, create a paused fixture, configure its objective, model and limits, confirm a budget adjustment, approve a bounded start, pause during active work, resume and stop. Verify persisted state after reload and controller restart.
- Try cross-origin requests, repeated clicks, simultaneous stale edits and invalid budget values. Verify no unintended mutation. Confirm that a budget increase alone never starts a paused campaign.
- Compare the UI to the operation ledger. Inspect audit events and check logs, dashboard responses and evidence downloads for exposed credentials. With network-only admission, record network provenance without claiming individual attribution.

## Per-project acceptance

**JEV.** Compare the imported campaign identity, operation and role counts, known and unknown usage, waivers, amendments, pending repairs, accepted tip and remote research ref against a frozen source report. Run the locked offline evaluator on a known passing case and a deliberately failing case. Verify the negative case cannot advance Git. Validate the existing budget block before considering any separate allowance change.

**Dendrite.** Verify the accepted baseline and every historic GPU attempt against available evidence. Reproduce the missing-Job case. Run a CPU smoke and a real staging GPU evaluation. Check paired seeds, protected experiment and environment inputs, and independent confirmation. Demonstrate a synthetic autonomous plan, worker patch, grade, acceptance or rejection and a subsequent plan consuming that decision. Missing objective, budget, acceptance policy or unresolved prior work must block live admission.

## Sign-off record

Attach a redacted report for each release. Include the framework and image digests, project pins, schema version, environment, test IDs, expected and observed results, evidence links, operation IDs, Git refs, before/after usage, outstanding risks and rollback result. Keep private campaign records outside this repository.

Record each campaign's first-run approval independently. Approval for one never unlocks the other. A release can pass staging while production remains paused. Do not retire legacy recovery assets until rollback and restoration are demonstrated.

## Native Codex release checks

- Repeat the offline sandbox probe with the pinned image on every eligible node. Verify a missing helper, disabled sandbox, wrong profile, unexpected environment or altered executable blocks admission.
- Use a separately approved synthetic turn to read a fresh workspace challenge through a shell command. Confirm the observed command completed, the answer matched and a single nonzero usage receipt was captured. Never put real login contents in test inputs or evidence.
- Test concurrent planner and worker arrivals, lease loss, profile renewal, interrupted receipt delivery and controller replacement. Demonstrate one active writer per profile and no automatic second charge.
- Verify the agent cannot access unrelated storage, controller APIs, Git write credentials or experiment credentials. Verify the evaluator receives only the bounded candidate and approved inputs. Reject changes to the agent template, security context, network policy or profile mount outside the reviewed configuration.

## Mounted workspace rehearsal

Run on Linux with a **disposable** PostgreSQL 16 instance selected via libpq,
`psycopg`, and a test cluster context able to create and remove namespaces.
Use a reviewed Python image pinned by digest with a non-root interpreter and
a tested storage class. The probe requires no Codex login, deploy keys or
product repository. It creates two temporary namespaces and a unique database
schema. Destroy the disposable database after inspecting the results.

```sh
export ARC_TEST_POSTGRES=1
python3 -m unittest discover -s tests
python3 runner/native/workspace_probe.py --storage "$TEST_STORAGE_CLASS" --image "$TEST_PYTHON_IMAGE"
```

Expect one mastermind, two reads of the same worker input and one grader Job.
The second reader has no output claim. The worker digests must match. The
coordinating process exits after each role. The next process recovers the
previous receipt and bytes from PostgreSQL. Check the same operation has three
collected attempts. Each input includes over 100,000 source bytes and a binary
fixture. The worker consumes the mastermind's reversed binary file. The grader
checks a candidate independently reconstructed by the controller and receives
fresh claims in its own namespace. The probe checks read-only enforcement,
token absence, empty logs, object and event contents, Job ownership and
claim identities. Confirm namespace and PV deletion after the run.

The harness uses a trusted operator's kubectl stream and deterministic programs.
This validates the storage prototype. It does not authorize pods/exec for the
production scheduler. Still required are production admission and transfer,
restart of the deployed controller, native image checks, corruption injection
and interrupted cleanup. A local-path claim size alone does not enforce a hard
write quota.

## Mounted coordinator rehearsal

With the same disposable database and cluster prerequisites, run from a Linux
host that can reach the test Pod IPs. Build the three test images from the
repository root with `runner/native/Containerfile.offline-turn`,
`runner/native/Containerfile.example` and `runner/native/Containerfile.transfer`.
Use immutable digests in the subscription, evaluator and transfer repositories.
The offline launcher is strictly for tests. Never promote it to a credentialed
namespace.

```sh
ARC_TEST_POSTGRES=1 python3 runner/native/mounted_rehearsal.py \
  "$OFFLINE_AGENT" "$EXAMPLE_EVALUATOR" "$TRANSFER_IMAGE"
```

For the dump check, set `ARC_TEST_DATABASE_CONTAINER` to the disposable
`arc-test-*` PostgreSQL container. The test restores into a separate database
named `restored`. Verify that every workspace recovers the same manifest,
input and result bytes. The test simulates both completed Job TTL and expired
workspaces, checks all claims are removed, and deletes its two namespaces.
Check for remaining PVs after namespace deletion. The diagnostic harness uses
a loopback API proxy and fresh test certificates. It replaces the coordinator
connection while a Job is in flight. It does not restart the production
Deployment or use its service account. Run the separate GitOps admission
suite against disposable bindings before any rollout.

### Mounted subscription qualification

Two synthetic calls on 22 December produced usage receipts. Mastermind Job
`fe4fcc74` used 23,060 input and 143 output tokens. Its shell exited 128
and the attachment was missing. A worker with an independent synthetic input,
Job `95bdb02f`, used 23,049 input and 169 output tokens. Its shell exited
zero but left no result file. Neither test passed. Admission denied the
subsequent offline worker lookup. No delivery retry or product launch followed.
The original admission pins were restored and the temporary claims removed.

The next separately approved rehearsal passed on 22 December. The mastermind
Job `40ed5e66` returned 22,757 input and 64 output tokens. The worker Job
`e887f451` returned 22,754 input and 62 output tokens. Each ran one command
with exit zero. The test verified the exact random marker in the mastermind
attachment and the worker's changed file, a source input larger than 100 KB,
empty Job logs and absent marker data in Job, Pod and event objects. The
temporary claims, Jobs and transfer certificate were removed. Argo restored
the original admission policies. This used 45,637 subscription tokens and
neither product ledger. The synthetic request exercises the mounted transport.
Product qualification still requires separately reviewed policies and trials.

The launcher now separates the controller task from the untrusted JSON context.
Run `runner/native/subscription_rehearsal.py` only with fresh approval, a
disposable database and drained probe admission. Require the exact marker in
both the attachment and the final changed file. Check both token receipts,
the empty Job logs and absence of marker data in Kubernetes metadata. Stop at
the first failed role. Store only the redacted report outside the checkout.

### GRM qualification

The server dry run in `runner/native/grm_check.py` admitted the managed
template and rejected initial release, excessive VRAM and an excessive deadline.
A separately authorized CUDA readback using `runner/native/grm_rehearsal.py`
on 22 December recorded Jobs `9f60f933` and `dccb52d1` completing in order.
The second queued while the first was active. Each verified 67,108,864 bytes.
Queued Job `fd92d64e` was cancelled without a Pod. This tested GRM with a
public fixture. The ARC evaluator path still needs a mounted GPU comparison,
a restart during queueing, simultaneous CPU progress and isolation checks.
Do not enable product GPU dispatch on the strength of this test alone.

### Controller regression checks on 22 December

The candidate controller passed 190 Linux tests with disposable PostgreSQL.
The mounted rerun used mastermind `1e598f2b`, worker `6b3d838a` and grader
`5cb839a5` with offline fixtures. Backup restoration matched the original
bytes and claim retirement passed. The preflight test admitted 110,000 bytes
of source under mounted defaults and rejected the same source with a 4096
byte workspace limit. Replaying an identical campaign request after a later
budget change returned the original result and left the new revision intact.
Reusing that request ID with a different payload was rejected.

Chrome loaded two paused cards on the production route. A separate candidate
page with synthetic data exercised resource details, opening and cancelling
an edit, and navigation to research. No browser write reached production.
Two separate unprivileged Pods in disposable namespaces received HTTP 403 from
the ingress and a refused connection to the controller service. A direct test
to the LAN IP from the Mac timed out before establishing a connection. This
does not establish the result from a LAN client. LAN verification and a
full edit against a disposable deployment remain outstanding.

### Two-campaign coordinator recovery

The extended `runner/native/mounted_rehearsal.py` passed in two disposable
Kubernetes namespaces on 22 December. Each of two independent local Git
repositories began with the same sealed fixture. After the first mastermind
started consuming its workspace, the test closed the leader connection,
migrated the existing schema, installed coordinator B and approved the second
synthetic campaign. During the second worker it repeated the transition back
to A. Six distinct Job UIDs finished, with the original A and B operation
identities intact. Four receipts settled exactly once. Each campaign spent
six synthetic units and added one research commit. Both main refs stayed
unchanged. A PostgreSQL dump restored matching manifests and artifact bytes.
After Job expiry all twelve claims were retired.

The first attempt exceeded the operating system's per-variable limit during
Git verification. Both temporary namespaces were removed. The passing run
kept one oversized fixture and a normal second input. Both coordinators used
the same candidate code. The two-image Argo upgrade, off-node restore and
the lost-settlement boundary still require independent tests.

### Subscription state

The 192-test Linux run covered a missing login before staging, replay after a
login change, profile locking, preflight refusal, provider errors, timeout,
lost delivery, mounted citations and altered evidence. A launcher that detects
a missing login before invocation writes a terminal no-start record and pauses
the campaign. A later login cannot turn replay of that operation into a paid
call. An ambiguous result after invocation still blocks the profile. Login
renewal through the dashboard remains disabled.

### Browser write rehearsal

Start `runner/native/dashboard_fixture.py PORT` on loopback with an empty
disposable PostgreSQL socket directory in PGHOST, ARC_TEST_POSTGRES=1 and
ARC_TEST_DATABASE_CONTAINER naming the disposable arc-test- container.
Use the controller dependencies and the tests in the same checkout. No
scheduler ticks occur. Run the following with Chrome and playwright-core
installed, forwarding the loopback port over SSH when necessary.

```sh
node runner/native/dashboard_check.cjs "http://127.0.0.1:$PORT"
```

The fixture creates an isolated schema and an inactive synthetic repository.
It supplies a simulated namespace quota and no real deploy key. The client
checks the offline fixture identity before writing. On 22 December Chrome
verified fleet health, a rejected resource increase, an accepted reduction,
audit history, replay, conflicting request IDs, a stale revision, two foreign
origins, reload persistence and research navigation. The client stops the
fixture at the end. The server times out after 150 seconds. Reconciliation of
a live product or an actual release change remains outside this test.

### Separate revision recovery

The process rehearsal ran on 22 December with controller trees `e843605`
and `a1d13bd`. A stopped after durable worker collection, with only the
mastermind receipt settled. B migrated the schema, recovered that worker,
graded the original revision and admitted the second fixture. A took back
leadership during the second worker. All six Jobs, four settlements, two
research commits, restored bytes and twelve retired claims matched expectations.

To reproduce, stage the two trusted controller trees in fresh directories.
Place their exact Git SHAs in REVISION at each root. Use the current test
harness with the B tree and set ARC_REHEARSAL_PREVIOUS to the A tree.
Set ARC_TEST_DATABASE_CONTAINER to the temporary PostgreSQL container
named with the arc-test- prefix. Run the mounted coordinator rehearsal above.
The coordinator imports are verified against each selected tree. With no
previous tree the harness uses the current checkout for both roles. This
uses local controller processes, Kubernetes execution and simulated inference.
It leaves Deployment replacement, Argo rollback and a separate off-node
restore to be tested.

The extended browser check also uses paired measurements with the candidate
seeds in reverse order. It verified pairing by seed, a numeric delta and the
SHA-256 of the downloaded canonical JSON. The research queue now includes a
revision for each editable direction. The PostgreSQL test exercises a stale
pause after reprioritization and requires the new revision before editing.

### Image and inventory checks

Built the controller from Git archives of e843605 and 89c1633. Each ran the
migration entrypoint with a read-only root and no network using a shared
temporary PostgreSQL socket. The A → B → A migrations succeeded. The Linux
CPU setup and lookup job passed. This is a schema smoke check. The running
production Deployment was unchanged.

The host's own LAN interface received 403 over the private ingress. The
tailnet browser read the production dashboard. A separate physical LAN
client has not been verified. Recheck ingress source-address preservation
on rollout.

### Mounted CUDA and CPU overlap

On 22 December 2026 a synthetic CPU probe reached the node-local API socket
despite deny-all egress. It had no service account token. The replacement
evaluator installs a thread-synchronized socket filter before reading input.
The CPU check then passed. One low-priority GRM Job (512 MiB requested,
120-second deadline) moved from suspended to running and completed in
26 seconds. CPU and GPU measurement windows overlapped. CUDA device writes
and host readbacks matched the CPU hashes for seeds 7, 42 and 97. Both
roles checked read-only input, absent credentials and denied IPv4/IPv6
TCP and UDP sockets. Collection verified the original Job and volume IDs,
manifest binding and result digest. All four claims were removed.

To repeat with permission, build the synthetic image from the repository root
using `runner/native/Containerfile.qualification`. Admit its exact digest only
while testing with no active campaign policies. Feed
`runner/native/qualify_transport.py` to the scheduler interpreter on stdin
with arguments `- IMAGE_REF cpu` before authorizing `- IMAGE_REF gpu`.
The latter dispatches one GPU Job plus its CPU comparison. On interruption
inspect the printed IDs before cleanup. Never replay an ambiguous submission.
Remove the qualification pin after collection. This check exercises runtime
transport and collection. It does not exercise campaign settlement or restart.

## Release evidence for fab8494

On 22 December 2026 the Linux and PostgreSQL suite passed 202 tests. An
isolated, network-disabled PostgreSQL 16 restore of a fresh off-node dump
ran the previous, candidate and previous controller migrations and API
reads. Both approvals stayed empty. All 906 history records, campaign
balances and 572 artifact hashes matched. No scheduler ran on the copy.

| Role | Previous release 2e1aa8e | Deployed release fab8494 |
| --- | --- | --- |
| controller | `sha256:61c342ae38d75a692d068da666332f52a88b43446c287af986d10bcca592d847` | `sha256:b9c382cd11c73fd892884b7f66e4172191cf4ffc16970315000b09db41140773` |
| subscription | `sha256:bd48f054ffcacf32c2eeedbe89fb5690a9a53a0b8a969efb432cb89052f0527c` | `sha256:2a02db5067eb79dd8c72a32b6c9caee132ce7f3a9f24c779a6915dd0d0a74bbd` |
| transfer | `sha256:cffa50d686ac06cb8b5acd41eb0296052e373ab95191fb12dc86b3c4bfc7eaf8` | `sha256:27e8ca91dabdea7a13182ccc38e12216128411f698dce73dce3c2abe0afa3dc6` |

The homelab publication workflow advanced GitOps from 304afae to 7aae234.
Argo converged on the new release. Repeating the same event preserved the
Git commit, controller Pod UID and zero restart count. To roll back a
compatible release, drain ARC role Jobs including suspended GPU work, check
pending refreshes and reservations, restore all three previous pins and
the matching release SHA in one reviewed GitOps change, and verify actual
Pod identity, one writer, approvals, evidence and spend. Incompatible state
requires an isolated restore and reconciliation before directing traffic.

Two rehearsals covered different failure boundaries.

- In an isolated Argo Application with a fresh database and no provider
  credentials, two campaigns each submitted a CPU fixture Job on 2e1aa8e.
  Argo replaced the Deployment during execution. The new leader settled
  both, then submitted one more Job per campaign on fab8494. Argo rolled
  back during execution. Generation three settled both original Jobs.
  Four unique Job UIDs matched four receipts and four artifact checksums.
  Each campaign spent two fixture units and paused. Paused, exhausted and
  explicitly blocked controls spent zero. An invalid digest failed render
  while the existing Pod remained ready. Restoring the valid pin recovered
  Argo health. The temporary Application, namespaces and volume were removed.
- The mounted coordinator rehearsal repeated 2e1aa8e to fab8494 and back
  with separate coordinator processes, simulated inference, disposable Git
  stores and six Kubernetes Jobs. It verified recovery after collection,
  single settlement, original identities, archive restoration and retirement
  of the twelve claims. It did not run the coordinator inside an Argo Deployment.

The subsequent combined test follows. Independent onboarding review and
owner-approved product canaries remain open.

## Combined mounted Deployment rehearsal

On 22 December 2026 Argo replaced the actual controller container from
2e1aa8e to fab8494 and back in isolated namespaces. The harness used the
shipped Coordinator, PostgreSQL, mounted transfer, a deterministic
credential-free agent, a sealed lookup grader and local Git remotes.
The deployment repository contains the runbook under
`tests/mounted-upgrade`. Treat it as a disposable test only.

The first replacement occurred while alpha's grader was running and beta's
worker result had been collected without settlement. Generation two settled
beta once and preserved the original alpha Job. It then admitted gamma.
Argo rolled back while gamma was grading. Generation three settled the
original operation. The advisory lock had one holder at each transition.
Paused, exhausted and incompatible controls incurred no spend.

The verifier matched nine distinct role Job UIDs to the persisted rows,
eighteen transfer helpers, six single-charge synthetic receipts and three
research commits. Each original main ref stayed unchanged. Restoring the
off-node backup into a network-isolated PostgreSQL instance matched the live
operations, manifests, results, usage and evidence. All 36 artifact hashes
and three restored Git object stores passed verification. The temporary
Application, namespaces and all twenty volumes were reclaimed.

### GPU restart checks

PostgreSQL tests replaced the coordinator while a simulated GPU Job was
queued. Its original UID survived release, draining and terminal observation.
The success case retained its receipt. A deadline failure recorded the reason
and left Git unchanged. A separate two-part test replaced the coordinator
after storing the first result and allocating the second workspace. It
verified seed order, distinct UIDs, no additional model turns, separate
queue histories and measurement-only settlement. Malformed plans, altered
seed receipts and attempts to publish a passing batch were rejected.

The live mounted CUDA check covered one Job. These additional recovery
and partition tests used injected observations. Neither product is qualified
for GPU dispatch by these results.

### Operator handoff on 22 December

An independent reviewer used the [onboarding exercises](campaign-onboarding.md#rehearse-without-a-product-or-a-subscription)
on Linux with Python 3.14.4 and isolated PostgreSQL 16.13. Local project
registration verified a passing receipt and a failing receipt. The controller
exercise passed five tests with no skips. A separate interrupted bootstrap
exposed a race between client disconnect and PostgreSQL lock release.
The bounded lock wait passed all three tests in
`runner.exploration.test_bootstrap`, including refusal of an active writer.

The Chrome fixture verified all seven daily rows, receipt downloads,
pagination, keyboard focus, quota enforcement, stale edits, duplicate
submissions, cooldown and cross-origin rejection. The synthetic leader
tests simulate settled expiry, one silent renewal and recovery of its Job
after restart. They leave a deliberate pause intact. The production account
probe established detection after an explicit renewal request. The [automatic recovery rehearsal](qualification-2026-12-22.md#automatic-recovery)
also exercised the real provider from a synthetic expiry. Natural expiry
and the separate physical LAN client check still need observation.

The production CPU qualification used the framework at `c5440cb`.
One evaluator rejected the out-of-scope edit and passed its approved field
checks and lookup benchmark. The other rejected an invalid scale and
returned measurement-only evidence for its smoke comparison. The four
Job UIDs, package pins, images and receipt hashes are in the private
activation record. Neither campaign started. These controls do not establish
a performance gain or authorize a change to a product branch.

## Concurrent campaign release checks

Drain active subscription work before upgrading the director and MCP contract.
Back up PostgreSQL and the accepted Git store together. Apply the previous
schema and run the new migration twice on a disposable database. The current
director uses contract version 7. Follow the [campaign upgrade checks](campaign-standard.md). Keep the controller,
subscription and transfer images on the same revision.

Run `test_scheduling`, `test_exploration` and the mounted suite against
disposable PostgreSQL. In `test_parallel_research`, hold A, finish B, then
verify a second decision starts C before A returns. Two passing candidates
must produce one acceptance and one stale evaluation. In
`test_parallel_cancellation`, replace the leader after an escalation, drain
the original Job and replay its receipt. Verify one charge and no publication.
Run the frontend browser checks for creation, editing, holds and agent state.

Before enabling a second live slot, rehearse simultaneous renewal, failure
recovery and a return to one slot on the intended paired runtime under an
approved test allowance. Verify mounted isolation and evaluator network
denial in the target namespace. Synthetic Jobs do not validate provider
capacity or authorise campaign starts.

### Matched synthetic scheduling check

The mounted one-slot and two-slot batch tests use identical tasks, a
90-token synthetic allowance and a deterministic passing evaluator. The
first report stays in flight until controller cycle 35. The second task
submits a patch. A repeated create with a fresh request ID must reuse its
investigation. Incidental edits in the report must never go to the grader.

| Campaign cap | Report start | Patch start | First acceptance | Final review | Tokens charged |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 8 | 40 | 47 | 52 | 12 |
| 2 | 8 | 9 | 16 | 42 | 12 |

These are zero-based reconciliation cycles on a disposable PostgreSQL and
local Git fixture. Both runs settled one finding, one patch and one grade
without duplicate workers. The comparison measures queue delay under a
scripted hold. It cannot establish live throughput or research quality.

## Fleet verification on 25 December 2026

Revision `72fbd28` passed the Linux suite (440 tests), CPU example and browser suite (11 tests). The private runner built the campaign and platform components from a clean checkout. The release check verified common pins and actual running images, including a suspended-state check with zero replicas. The authenticated HTML entry point redirected to sign-in. A follow-up check confirmed that active databases had the expected schema and each provider matched its controller.

The clean build previously stopped on a browser test timeout before promotion. The test now waits for the confirmation dialog and the matching response. Offline tests covered failed health, missing instances, stale pins and mismatched runtime digests. Repeated migrations on isolated restores preserved existing values. No live research, paid model request or product publication was part of these checks. Returning a suspended user and recovering from a broken live upgrade were not exercised in production.
