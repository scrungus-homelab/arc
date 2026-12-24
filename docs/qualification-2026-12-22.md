# ARC release qualification, 22 December 2026

## Scope and ownership

The controller release passed deployment and offline recovery checks. Each
product owner approved exactly one trial and a pause. Continued research,
draft PRs and product main changes require separate decisions. Operators own
recovery, access restrictions, registry publication and GitOps rollback.
Product owners own package pins, benchmark criteria, trial limits and evidence
review. The [roadmap](production-roadmap.md) tracks open checks.

| Component | Verified revision or SHA-256 |
| --- | --- |
| ARC | `266241a9229b521fb494ceb385e62858f8cfdbb7` |
| GitOps release | `a968c005d269cab765fef7edb2648957feb1e83b` |
| GitOps policy binding | `4bb3968c0da8e1880c15807f210075ce5c9d1503` |
| controller | `sha256:eb05572163a04e888a7fde7c8f8e882839ff83c6359c380b23d4e72c43fc6232` |
| subscription | `sha256:255325605fc80349fd2ed772739f7a07bf6eefa29772616dfac6eba60b6aa67a` |
| transfer | `sha256:2388f0faf51b840cf259281f9bf2ac6bdb19b2e9932d6ad1f7213c51f75874e7` |
| Field evaluator package | `ca3a33dab1f55e9bf41916b7858136ca7815737d` |
| Field evaluator image | `sha256:96de6f0dde13f0cba85ebf84545049a8a22838e7a363dbc064af5bc6cc12a936` |
| Paired evaluator package | `66c9ad91a84da1cf4191af07dac704f0db23c104` |
| Paired evaluator image | `sha256:439b648cf008fbca80ea2b953c83b90274f0eb7ffbaf9da61d10f8f0cadc3bb9` |

The [image workflow](https://github.com/scrungus/homelab/actions/runs/51159553822)
and [policy workflow](https://github.com/scrungus/homelab/actions/runs/51159777786)
succeeded. The controller image matched the live Pod. Argo reported Synced
and Healthy. The two role images are the pins for newly admitted Jobs.
Product branches and configuration are intentionally separate from ARC.

## Checks and limitations

- Linux and PostgreSQL 16 passed 221 tests. The bootstrap suite separately
  passed three tests, including interrupted initialization. See the
  [independent onboarding report](controller-validation.md#operator-handoff-on-22-december).
- Before admission, both dedicated keys read the expected main and accepted
  refs. Two CPU Jobs per product ran in isolated evaluation Pods. Job IDs
  `be236748` and `4b1696b9` rejected the unauthorized edit and passed the
  field checks respectively. The latter rebuilt offline and ran 30 lookup
  processes per arm. Jobs `a5e804a5` and `7c8b4210` rejected an invalid
  scale and returned a smoke measurement respectively. All evaluator logs
  were empty. The four input and four output claims were retired.
- The field campaign retained its historical waived null receipt, the
  repair-specific grant and the reviewed unbound journals. Known spending
  was unchanged when the owner approved a separate ceiling. All 49 reports,
  21 blobs and 433 loop events resolved by hash.
- A prior GPU attempt has no terminal record. The product owner accepted
  retention without replay. The new CPU comparison separates calibration,
  development and confirmation seeds. The exploratory limits derive from
  three baseline seeds. Logging emitted empty-slice warnings and the probe
  summaries were finite. Reassess thresholds before expanding the study.
- Two off-node PostgreSQL dumps, before and after enrollment, restored
  in isolation. Running the previous, candidate and previous schema and
  read APIs preserved both campaign summaries, 906 history entries and
  all 572 artifacts totaling 49,661,792 bytes. No scheduler ran on either
  restore. The [mounted rehearsal](controller-validation.md#combined-mounted-deployment-rehearsal)
  separately covered in-flight replacement and rollback.
- Chrome read both campaigns through the private route. A client bound to the
  host's Wi-Fi address received 403 for reads and writes to the Ethernet
  address, including requests with a forged forwarding header. A Mac on
  another LAN timed out. A separate device on the ingress subnet remains
  unverified. Retain network restrictions and operator-only credential setup.

Preserve private import reports, signed-off policy digests, Job identities,
backup hashes and receipt bodies outside Git. Drain incompatible work before
restoring prior pins. The previous controller at `c5440cb` blocks all unknown
charges including waived history. Keep campaigns paused on rollback. Retain
the current database and evidence unless a coordinated restoration is
necessary. Reconcile any later Git publication and charges before resuming.

## First live trials

The field trial consumed 60,217 planning tokens and 95,405 worker tokens.
The worker exceeded its 80,000 reservation. Its receipt brought known
spend to 8,831,775 against an 8,836,153 ceiling. After a rollback preview,
the operator submitted the saved patch for grading without further inference.
Job UID prefix `b7a615e1` returned a pass. Before the patch both blank
inputs were accepted. Afterwards both were rejected and both normal
values remained accepted. The evidence checksum verified. The remote
research tip advanced by exactly one child with a one-line change to the
approved file. Main stayed unchanged. ARC cleared approval and paused.

The paired CPU trial consumed 82,964 planning tokens. ARC blocked the
worker because the remaining 77,036 would not cover the 80,000 reservation.
After a rollback preview, the owner approved a reduced reservation for
that same investigation. The worker consumed 106,250 tokens and returned a
single-file patch. Both receipts matched the ledger. ARC blocked dispatch
at 189,214 tokens against 160,000. The operator retained the 29,214 overrun
and submitted only the approved CPU comparison from the saved patch.
No historical GPU work or subscription turns were replayed.

The 0.75× scale comparison completed in CPU Job `3455556a`. Each of the
first three rows required a gain of at least 0.00005 in each column.
Absolute null effects had to stay at or below 0.06.

| Metric | Development | Confirmation |
| --- | ---: | ---: |
| Connected improvement | 0.207511 | 0.050640 |
| Communication gain change | 0.097106 | −0.097661 |
| Message gain | −0.000000604 | 0.000004188 |
| Absolute null communication gain | 0.010088 | 0.007305 |
| Absolute null message gain | 0.000000166 | 0.000000163 |

The evaluator rejected the candidate. Message gain missed both thresholds
and communication gain reversed on confirmation. The evidence checksum
verified. Both refs remained unchanged. Approval cleared and the campaign
paused. Both campaigns have now used their only approved trial.

The pre-grading dump restored in isolation with 585 verified artifacts,
906 history rows, three matching receipts and both campaigns paused.
The previous, deployed and previous controller images read the same
balances and graph data in sequence without a scheduler. This exercise
did not roll back live Git state. The two additional recovery tests in
`tests/test_mounted.py` cover both overrun points and duplicate rejection.

## Draft PR access

GitOps revision `7e84924` enabled the private GitHub App on the production
controller without changing its release. Argo reported Synced and Healthy.
The installation listed exactly the two enrolled repositories and granted
pull request write and metadata read access. The controller requested
a separate installation token for each repository, verified its scope,
listed open pull requests and revoked both test tokens. Both campaigns
remained paused with unchanged spend.

Draft creation is an operator command. No product draft was created.
The owner temporarily added a private test repository. Its synthetic
main, research and frozen snapshot refs were verified. GitHub rejected
creation with HTTP 422 on two independent synthetic snapshots because it
could not read all refs. Listing open and closed PRs confirmed zero drafts.
After the owner enabled Contents read-only, ARC `a320ac0` requested a
single-repository token with that scope. A new synthetic benchmark against
the disposable repository's main produced a receipt and a frozen snapshot.
GitHub created one draft with a synthetic receipt link. The harness dropped
the response after creation. Two subsequent attempts recovered that same
draft by lookup. GitHub reported one PR in total. Both product PR list
checks also passed. The synthetic link used a placeholder origin and
does not expose production evidence.

The draft was closed unmerged, the test token and deploy key were revoked,
the isolated database was retired and the private repository was archived.
GitHub denied CLI removal of the test repository from the installation.
The owner can remove that selection in GitHub App settings.

## Automatic recovery

An isolated PostgreSQL fixture recorded a settled expired session. The
coordinator queued one automatic recovery and submitted the pinned
subscription Job in the inference namespace. After replacement the next
coordinator observed the original Job (UID prefix `acfff2e1`). The CLI
reported `account_detected`. A further tick issued no request and manual
refresh was unavailable. The Job logged zero bytes. Production remained
at four turns, 119 usage entries and zero production refresh requests.

This was one authorized real account refresh without inference, triggered
by a simulated expiry. It verifies the recovery path. It does not establish
that a naturally expired token rotated. Never invalidate the shared login
for a rehearsal.

## Post-trial upgrade

The [release workflow](https://github.com/scrungus/homelab/actions/runs/51178950526)
promoted ARC `9a51a2a3876f5080a9a26abcbdefdde0a1257f33` through GitOps
`25eaba8b15984f63ef5abb6c87fa49c44d7c7e9b`. The Linux suite passed
224 tests. Helm lint and Kubernetes server dry run passed. The release
pins matched all three published digests.

| Image | Digest |
| --- | --- |
| arc/controller | `sha256:1a5adca001f61d72267ddf93fd9885e9237e85694f70aa025a5c277bbc7ba47a` |
| arc/subscription | `sha256:74f31352e52a85ec071183f12d3bd2cb157b3fe92d14f33be4c2cea5d3c52dae` |
| arc/transfer | `sha256:dd88ff069015916572be2d240dce3aff5ddf38d3f333092ad32bbf0371a12ac9` |

The final off-node restore used isolated PostgreSQL 16. The previous,
candidate and previous controller read both completed campaigns. Both
evidence digests, all four charges, 906 historical records and 598 artifact
checksums verified. The live controller was replaced after grading drained.
Argo reported Synced and Healthy. Chrome loaded both research views.
Both campaigns remained paused with unchanged spend, no blockers and no
active approvals. This upgrade did not exercise live in-flight work.

## In-flight synthetic upgrade

The owner chose synthetic campaigns for the remaining upgrade check.
In two disposable namespaces, Argo replaced the previous controller
(`9a51a2a`) with the current production version (`a320ac0`) and rolled back.
The run used the homelab `tests/mounted-upgrade` harness at `450bfac`
with controller and transfer images pinned to the corresponding releases.
Deterministic offline agents and a sealed lookup grader used only synthetic
data and local Git remotes. No Job mounted a subscription profile.

- Alpha's original grader (`fc674db9`) survived the upgrade. Beta's
  worker result (`28cbc718`) was collected before replacement and settled
  exactly once afterwards.
- Gamma planned on the new controller. Its grader (`a86d0f21`) was running
  during rollback and the original operation completed on the previous release.
- Three leader generations each held the writer lock exclusively. Nine
  role Jobs and eighteen transfer Jobs completed. Six synthetic usage
  receipts and three single-commit research advances matched the original
  Jobs. All three campaigns paused. Paused, incompatible and exhausted
  controls incurred no new charges.
- An isolated PostgreSQL restore matched campaign balances, operation and
  Job identities, receipts, manifest hashes, results and evidence. All 36
  artifact hashes verified. Three off-node Git bundles passed `git fsck`
  with the expected main and research refs.

Production stayed on `a320ac0`. Both product campaigns remained paused
with unchanged balances and evidence. This rehearsal consumed zero
subscription tokens. Production GitOps still drains active Jobs before
changing release pins.
The temporary Argo Application, two namespaces and all 20 volumes were removed.
