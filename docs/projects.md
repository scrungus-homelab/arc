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

## Mounted workspace v1

All production research jobs use mounted workspaces. The launcher refuses
inline arguments and the controller never retrieves results from pod logs.
Reconcile missing receipts against the original manifest and journal before
issuing further work.

The controller stores a private manifest as UTF-8 JSON with sorted keys, ASCII
escapes, compact separators and no trailing newline. Its SHA-256 covers those
exact bytes. Reject additional fields, aliases, duplicate keys and other encodings.

| Field | Meaning |
| --- | --- |
| `version` | Integer 1 |
| `operation`, `attempt`, `workspace` | Lowercase canonical UUIDs for the work item, role invocation and private workspace |
| `campaign`, `role`, `parent` | Campaign name, mastermind/worker/grade, and preceding attempt UUID (null for mastermind) |
| `base`, `main`, `package` | Full lowercase Git SHA-1 pins for the accepted snapshot, upstream and reviewed package |
| `image` | Approved role image including its registry and SHA-256 digest |
| `limit`, `expires` | Positive total input byte ceiling and UTC Unix expiry in whole seconds |
| `files` | Nonempty array sorted by unique relative POSIX path. Each entry has `path`, integer `size`, lowercase hex `sha256` and `access` equal to `ro`. |

Reserve `request.json` for the canonical private request. Place source under
`source/`, supporting files under `artifacts/` and grader-only inputs under
`protected/`. Exclude Git metadata. Keep the manifest outside the file tree.
Accept only regular single-link files and their parent directories. Verify the
complete inventory against controller-approved paths and bounds after the writer
has exited. Never follow links. Materialize verified bytes into a fresh claim
local to the next role's namespace. Readers mount inputs read-only. Scratch and
output are separate, and an output cannot authorize itself as the next input.

Pass only opaque IDs and the manifest digest to the launcher. Do not log request,
result, file names or file content. Bind the claim and Job UIDs to the attempt
before accepting output. After a restart reconcile the original identities and
digests. Block on drift, unsupported versions or expiry. Independently reconstruct
grading input from the accepted snapshot and allowed patch, then add the reviewed
package and protected data. Never mount the worker's output volume in the grader.

### Research tools and supporting files

Keep `.arc/project.json` and `.arc/project.py` at the reviewed revision. The
controller supplies the role-specific MCP tools. The product package cannot
register servers, override permissions or select another campaign.

The director writes files under `/handoff`. ARC supplies them read-only under
`/input/tree/artifacts` to the worker. Use `artifacts.cite_input` with the
filename and a request ID to reference an input. ARC checks its digest and
links the citation to the report on settlement.

A worker can submit supplementary files under `/artifacts-out`. Keep source
changes in the working tree and scratch files under `/tmp/arc`. Each handoff
allows up to 64 regular, single-link files in a flat directory and 4 MiB
combined. ARC stores successful submissions by SHA-256 in PostgreSQL. The
256 MiB campaign quota counts logical bytes, including staged uploads. A
collection failure is flagged on the report and leaves source grading intact.

Only the count accompanies the report in the briefing. Use `artifacts.list`
with the report ID to get names, sizes, digests, media types and output IDs.
The media type indicates whether ARC can return a UTF-8 excerpt. Treat both
text and binary files as untrusted. Use
`artifacts.read` for a bounded text excerpt. A director can pass selected
`artifact_ids` to `investigations.create` without reading their contents.
They travel with that investigation. Avoid collisions with new handoff names.
The combined input must fit the same handoff limits. Files carry no
verification status. Graders receive the independently rebuilt
candidate without these files.

### Private inputs for mounted evaluators

Use the campaign shell for private service work in an agent turn.
Its optional `files` argument accepts up to 16 repository-relative text paths
from the current revision under the repository read policy. The combined JSON
encoding must fit 4 MiB. The shell works on temporary copies. Review code before
running it with access to campaign secrets.

When the registered evaluator needs fresh private data, include a regular
UTF-8 `.arc/prepare.sh` in the approved package commit. Include the lowercase
SHA-256 of the committed script in the reviewed evaluator grant under
`criteria.prepare_sha256`. The package pin, script digest and evaluator image
belong to the same approval. Neither a candidate nor a chat tool can register
a preparation script. Existing file checks and diagnostic probes stay independent.

ARC starts `/bin/sh prepare.sh` in a fresh campaign shell. Use a self-contained
script with dependencies from the verified environment. Use read-only credentials
and idempotent reads because interruption before sealing can require a new read.
Write only the intended bytes to standard output and exit successfully.
The script has 20 seconds. The existing 4 MiB handoff limit applies. An empty
result, a literal secret value or a failed command prevents grading. Review the
script and dependencies for disclosure risks including transformed credentials.
Never use candidate files to produce trusted evidence.

The isolated evaluator reads `/input/tree/protected/input`. The request's
`prepared_input` records operation, package, script digest, environment image
and input digest. ARC retains the bytes in the operation manifest and reuses
them for its retries and seed batches. The project must verify the source's
authenticity, coverage and suitability independently of candidate output.
The digest binds the received bytes and cannot establish those properties.

### Mounted evaluator isolation

Ship Linux libseccomp.so.2 with the trusted evaluator. Use
`arc_lab.controller.mounted.run_grade(key, path, grade)` in its dedicated
process before opening input or executing candidate code. Custom entrypoints
must call `mounted.isolate_network()` first. The irreversible filter permits
local Unix sockets, blocks Internet socket creation and blocks io_uring
setup. Children inherit it. Missing libraries or unsupported kernels must
fail closed. Do not pass open network descriptors to the process. Keep
namespace egress restrictions, credential isolation and read-only inputs.
Test both positive and negative controls in each pinned product image.

### Independent GPU seed batches

An opt-in mounted GPU policy can declare `seed_batches: [[7, 42], [97]]`.
Use two to sixteen nonempty lists of up to 64 distinct unsigned 32-bit seeds
each. No seed may repeat across batches. Disable evaluation overlap. Each
Job must independently fit the reviewed GRM deadline (at most 300 seconds),
including startup. Stateful training across Jobs is unsupported. Leave this
field absent for ordinary grading and for projects without a qualified batch
evaluator.

The grade packet includes `seed_batch` with one-based `part`, `total`,
ordered `seeds` and a `plan` digest binding the original request and all
partitions. Return `measured` with an exact copy of `seed_batch` under
`evidence` and a `measurements` array containing one object per requested
seed in order. Each entry requires the integer `seed` and at least one
additional field. Use `baseline` and `candidate` for paired comparisons.
Evidence is bounded to 512 KiB per batch. Results are measurement-only and
cannot publish a research commit.

Each batch has its own workspace, immutable manifest, Job UID and result
digest. ARC rechecks the committed prefix before preparing the next batch.
Only the controller authorizes the next Job. Recovery continues from the
stored batch after replacement. A missing Job, changed seed, bad receipt or
uncertain result requires review. A pause stops further batches after the
current measurement. It does not grant permission to replay any measurement.

## Promotion benchmarks

A promotion is a new mounted grade operation with the original accepted
worker attempt as its provenance. The controller verifies that attempt
against the campaign acceptance record. The new workspace contains a fresh
snapshot of current main and the entire validated delta to the research tip.
It reuses no worker files. Both manifest base and main identify current main.

The grade request adds `promotion.comparison` and `promotion.research`.
Its criteria come from the separately reviewed `promotion_criteria` policy.
Run the protected checks and a fresh baseline and candidate benchmark in the
same evaluator. Enforce the reviewed thresholds in the product evaluator.
Return `verdict="passed"` only if all checks and thresholds pass. The evidence
must include the original `comparison`, boolean `checks_passed` and nonempty
`baseline` and `candidate` measurement objects. Include units, paired seeds and
environment information appropriate to the project. Keep secrets and source
files out of evidence. Unsupported evaluators must fail closed.

A measured result alone cannot qualify a proposal. Independent seed batches
are measurement-only and cannot use this path. Drain director version 3
operations before rolling back to a controller without promotion support.

## Advisory measurements

Every subscription campaign can test retained changes. A worker or analist
calls `measurements.propose` on a report-only turn with a unique request ID,
implementation node ID, hypothesis, falsifier and exactly one of `check` or
`size`. The implementation must come from a finished worker on the same
repository, base and package. ARC checks the original edit scope and the
current grant. Rebase explicitly if the research branch has advanced.

### Check a changed file

This synthetic request compares JSON values. It works with either built-in
checks or a project evaluator as the primary gate.

```json
{
  "request_id": "verify-total",
  "implementation": 57,
  "hypothesis": "The example report preserves the total",
  "falsifier": "The report is missing or differs from the expected JSON",
  "check": {
    "path": "result.json",
    "test": "json-equals",
    "value": "{\"total\":3}",
    "positive": "{\"total\": 3}",
    "negative": "{\"total\":4}"
  }
}
```

The check object must fit in 8 KiB. Use `contains`, `excludes`, `equals` or
`json-equals` and supply passing and failing file contents. ARC runs
`repository.check.v1` in the pinned checks image on CPU. It compares the
baseline and candidate and verifies the controls. The controller repeats
the comparison against the sealed inputs before recording the receipt.
This measures one changed file. It cannot execute submitted code or prove
the result generalizes beyond that file.

### Register a project workload

The project owns its workloads and success criteria. A reviewed grant can
name a family implemented by its pinned evaluator and set ceilings per
approval. For example, the bundled synthetic evaluator supports this grant.

```json
{
  "evolution": {
    "family": "lookup.workload.v1",
    "measurements": 4,
    "methodology_turns": 3,
    "nomination": true
  }
}
```

Omit the family for file checks alone. Omitting the counts leaves ordinary
resource, capacity and budget limits in force. A zero ceiling permits no
further work of that type. Analist and replication turns consume agent slots
and token reservations. The methodology allowance is shared with knowledge
review. Only one diagnostic can be reserved per investigation.

Use `size` (8–256) for a registered workload without seed batches. The
mounted grader receives `measurement` containing `family`, `size` and
`implementation_digest`. Return verdict `measured` with integer evidence
fields `size`, `samples`, `seed`, `cpu_ns`, `baseline_errors`,
`reference_errors`, `candidate_errors`, `replay_errors`, `good_errors`,
`broken_errors`, `holdout_good` and `holdout_broken`. Count errors against
the supplied sample count. Qualification requires positive CPU time within
the reviewed CPU allocation times the deadline, clean baseline and good
controls, detection of broken controls on both sets and identical candidate
and replay error counts. ARC binds the recipe, request and Job to the
implementation. No diagnostic can publish a change.

### Using the synthetic recipe

The single-line fixture starts with `linear`. Retain a change to `indexed`
for a correct implementation or `sorted-only` for a bisection algorithm that
assumes sorted input. These names select sealed functions in the example
image. Submitted source is never executed. The fixture compares ordered and
shuffled membership queries, repeats the candidate run and samples fresh
duplicate-heavy controls. A valid version must detect the known broken
implementation on both control sets, report no baseline or known-good errors,
reproduce the error count and stay within the reviewed compute limits. The replay seed stays in private evidence.

| Tool | Who can call it | Effect after successful settlement |
| --- | --- | --- |
| `measurements.propose` | Worker or analist | Request a separate diagnostic on the report-only turn. |
| `methodology.commission` | Mastermind or analist | Queue an analist review or a worker replication respectively, with a target node, title and body. |
| `evaluators.inspect` | All three | Immediately read the version, tier, recent proposals and votes by evaluator node ID. |
| `evaluators.propose` | Analist | Open a promotion or demotion against a measurement node. |
| `evaluators.vote` | Analist or mastermind | Record one approve or reject decision with a reason for this proposal. |
| `evaluators.flag` | Analist or mastermind | Record a concern against an evaluator version. |
| `evaluations.request_final` | Mastermind | Select one retained implementation for the primary grade instead of assigning a worker. |

Use a unique request ID per write. Retry a lost response with the same ID
and arguments within the attempt. Pending writes settle only after a valid
receipt and the token checks. A counterexample or failed control requests
an analist review within the methodology allowance. The analist uses the
worker transport, with separate controller-assigned tools, prompt and usage
attribution. Findings can link back to measurements and implementations.
Commission another analist turn to vote after a proposal becomes visible.

Both voters must agree on the same revision and evidence. A rejection leaves
the existing tier unchanged. Failed controls suspend the version immediately.
Tier 2 remains advisory. No vote or measurement can bypass the primary gate.
An experiment stays available for later nomination. Ordinary implementations
go straight to primary grading unless the grant requires nomination. Upstream integrations retain their existing mandatory grade.
When nomination is true, allow a later director turn and enough remaining
tokens for its normal reservation. Production comparison and publication
still require separate operator action.

Research operations use director version 7. Drain them before rollback.
Rehearse the [mounted tests](../tests/test_mounted.py) with disposable
PostgreSQL and run Linux isolation checks before deployment.

### Rehearse adaptive grading locally

On Linux, use rootless Podman and point libpq at a disposable PostgreSQL
database where the test user can create and drop schemas. From the ARC root run

```sh
podman build -f Containerfile.checks -t localhost/arc-checks:trial .
ARC_TEST_POSTGRES=1 ARC_TEST_CHECKS_IMAGE=localhost/arc-checks:trial \
  python3 -m unittest discover -s tests -p test_mounted.py -k portable_experiment -v
podman build -f runner/native/Containerfile.example -t localhost/arc-grade:trial .
ARC_TEST_POSTGRES=1 ARC_TEST_EVALUATOR_IMAGE=localhost/arc-grade:trial \
  python3 -m unittest discover -s tests -p test_mounted.py -k adaptive -v
```

The harness resolves the local image once, binds its digest to the fixture
and runs by image ID with networking disabled. It checks the controller's
sealed input, termination receipt and result across restarts. The two
corruption tests use in-process grading to inject invalid results. Agent
turns and Kubernetes Job delivery are simulated. Namespace admission and
network isolation still need separate checks before deployment.

## Campaign knowledge and observations

The Research panel separates the **Exploration graph** (investigations, decisions, implementations and evaluator receipts) from the **Knowledge graph** (scoped claims, dependencies and review history). Follow a claim's evidence link to the original exploration record. The observation timeline lists permitted events from settled turns. The controller does not reconstruct events missing from older receipts.

### Campaign defaults

Every controller campaign has a PostgreSQL knowledge graph. ARC includes knowledge in each new subscription operation. Use matching controller and subscription images with mounted-v1 for interactive MCP tools. Existing receipts and frozen operations retain their original contracts. Pause and drain older work, migrate the schema, then review the effective policy and renew any changed approval binding before resuming.

The policy can tune these defaults. This synthetic example shows an explicit override.

```json
{
  "knowledge": {
    "methodology_turns": 2,
    "retention": 10000,
    "sources": {"input-contract": "v2"},
    "rules": {"executions": 3, "variation": "datasets", "datasets": 2}
  }
}
```

All fields are optional. By default ARC retains 10,000 observations per
campaign. Analist work shares the [measurement](#advisory-measurements)
methodology limit. If both sections give an allowance they must agree.
A zero allowance keeps search and operator access available. The approved
token budget still applies. Review the [upgrade checks](campaign-standard.md)
before migrating a running system.

### Proposing and reviewing claims

Workers, the mastermind and the analist use `knowledge.search`, `knowledge.read`, `knowledge.propose_update` and `knowledge.challenge`. Search by text, type, status, exact subject or related claim ID. Use `queue="review"` for review work. A page can be empty after eligibility checks. Continue with `before=next_before` while a cursor exists. A returned claim ID is also its exploration reference. Cite original exploration IDs in `evidence_ids` and claim IDs in `dependencies`. The dashboard accepts operator proposals, corrections and challenges.

The mastermind can assign an analist turn with `methodology.commission` targeting a claim ID. The analist can commission replication and use `knowledge.plan_validation` and `knowledge.review`. A review can validate, dispute, defer, reject or withdraw. Rejecting a pending correction leaves the previous claim in place. Disputed and stale records appear as warnings. Challenges request review without revoking an endorsement. Historical revisions remain available by ID and revision. A proposal awaiting review never overwrites a current finding.

MCP writes settle after a successful, within-reservation receipt. Use unique request IDs and retry identical payloads only. Re-read before modifying a revision. Simultaneous updates against an old revision cannot overwrite a committed change. The controller checks provenance and eligibility. An explicit agent turn interprets the evidence. Search, briefing construction and eligibility checks make no inference calls. A knowledge entry never authorises a grade, acceptance, higher budget or publication.

### Evidence and applicability

- An observation needs a retained event attached to a cited record. A fact or constraint needs a key from the approved source map. The analist reviews the meaning of the statement.
- A result is scoped to one independently evaluated execution. A finding needs a precommitted validation plan and distinct eligible runs after the plan. Repeated citations of an operation count once. Eligibility alone cannot establish the conclusion.
- A plan supplies `executions` and `variation` plus any additional minimums. Variation may be `repeatability`, `seeds`, `datasets`, `methods` or `environments`. Each review accepts up to 16 exploration records. Every project rule and plan requirement must pass. Optional `controls` lists required lookup controls. Unsupported dimensions stay unmet. There is no universal statistical confidence threshold.
- The lookup fixture distinguishes input sets by recipe and size. Its private holdout seed is excluded. Explicit seed batches provide sample IDs. Environment comparisons use the recorded resource profile. Other workloads need reviewed evidence projections for additional dimensions.
- The controller rechecks policy, evidence, method suspension, source versions and dependencies on read. Changed research bases conservatively invalidate measured conclusions. Opposite verdicts on the same implementation request review. An analist must resolve ambiguous comparisons. Due dates use `review_days` and become visible on retrieval without creating paid work.
- Hypotheses, theories, heuristics, questions and human assertions remain leads. Submit a scoped finding separately when experiments support one.

Briefings add at most five excerpts within 2 KiB. The controller uses direct graph links, PostgreSQL text matching, warning and review flags, constraints and stable IDs. A worker can search for additional leads. Agents must check applicability and treat all retrieved text as untrusted.

### Observation timeline

Use `observations.search` with optional query, investigation, source and base filters, then `observations.inspect` for a window in the same source. A source is a settled report, decision or evaluator record. The timeline projects fixed tool names and dispositions, command success or failure, file-change indicators, primary verdicts and lookup diagnostics. It excludes arguments, file contents, raw terminal output, protected examples and private reasoning. Tool calls and the bounded runner activity log are separate sequences grouped at settlement. The step is a position within this projection. It cannot reproduce the precise interleaving of the two streams.

Each source has at most 64 events. Gaps indicate truncated capture. The campaign retains 16 to 100,000 events (default 10,000). Expired references return an unavailable window. Retiring observations leaves the exploration receipts in place. Inspecting an event never executes code.

### Importing historical knowledge once

For a new campaign, select a connected repository in **New campaign**. Under **Repository history**, select **Review and import existing work**. Choose up to 50 recent first-parent commit subjects and up to four exact document paths. Personal GitHub selections use the verified default branch head. Registered repository bindings use main. The dialog accepts up to 128 KiB of excerpts.

Select **Preview history**. Read the source revision, excerpts and coverage counts, then check the approval box and confirm creation. Preview and import use zero model tokens. The estimate divides the excerpt character count by four to approximate one read. Actual tokenisation varies. This excludes the prompt, reasoning, output and any experiments. No analist turn is scheduled.

ARC re-reads the selection on confirmation. A changed digest or failed import rolls back creation. Successful creation saves the paused campaign, leads and one-time receipt together. Starting without historical leads preserves normal knowledge capture.

#### Controller command for existing campaigns

Start with a paused, drained controller campaign. For first-generation histories, finish the existing frozen `import-history` process first if the data is still outside PostgreSQL. For a repository new to ARC, verify GitHub App access for that repository and create the campaign. No previous ARC run or research branch is needed.

Preview either source in the controller environment. Treat the JSON as private. Review every excerpt for confidential content, misleading claims and embedded instructions before applying.

```sh
python -m arc_lab.controller knowledge-import "$CAMPAIGN" --source history
python -m arc_lab.controller knowledge-import "$CAMPAIGN" --source repository --path README.md --commits 20
```

Repeat the chosen command with `--apply "$DIGEST"` using its preview digest. A changed preview requires another review. Each campaign can import each source once. The transaction stores a receipt with the claim IDs. A retry returns that receipt. Withdraw unwanted leads through review. There is no ongoing synchronisation.

- History considers up to 500 recent exploration entries and 500 frozen records ordered by path, relation and descending ordinal. It uses research text, evaluation dispositions, historical decisions and selected summary fields. It cannot reconstruct missing observations.
- Repository import reads up to 100 first-parent commit subjects from main (default 20) plus up to 16 explicitly named regular Markdown, reStructuredText or text files. Use `--commits 0` for documents alone. ARC records the Git revision and document offsets. Each document is split into 1,600-character excerpts. The repository limit is 500 entries.
- Check `capped` for inputs exceeding the scan limits, `skipped` for empty or unsupported content inside those limits and `truncated` for shortened titles or excerpts. These counts exclude unrelated record types. Review the included items before consuming the one-time import.

Each item enters the review queue as an unverified assertion with a source reference. The mastermind can commission the analist to withdraw a lead or propose a scoped revision with evidence. The usual validation checks apply. Importing never starts a turn, grants approval, changes spending or moves a Git reference.

## Asynchronous investigations

A campaign's optional integer `concurrency` is an upper bound of one or two
inference turns. Omit it on creation or send `"auto"` to follow shared
capacity. Omitting it on Configure retains the existing choice. The campaign
response includes `capacity_status` and `agents`. These are snapshots and
grant no permission to start work.

The mastermind can submit this `investigations.create` request and continue
planning immediately. Use a unique request ID for each distinct write.

```json
{
  "request_id": "inspect-order-1",
  "title": "Check whether inputs are already ordered",
  "body": "Measure ordered runs on the held-out inputs and report exceptions.",
  "targets": ["lookup.txt"],
  "expected_output": "report",
  "wake_policy": {
    "batch": "ordering",
    "early_escalations": ["invalidated_assumption"]
  }
}
```

| Tool | Behaviour |
| --- | --- |
| `agents.list` | Show local assignments, roles, states, starting revisions, targets, elapsed time and slot counts. |
| `campaign.capacity` | Mastermind and analist only. Inspect limits, usage, holds, available tokens and pending grades. |
| `investigations.check_overlap` | Supply title and optional targets, hypothesis IDs or artifact IDs. Inspect match reasons before delegating. Shared files alone do not prohibit work. |
| `investigations.list` | Pass the returned snapshot with the next page's `before` cursor. Refresh after a queue change. Inspect owner, dependencies, grades and evidence IDs. |
| `investigations.create` | Return an ID and overlap hints. Equivalent work reuses its ID. Workers can propose follow-ups. Only the mastermind schedules agent proposals. |
| `investigations.reprioritise`, `investigations.exhaust` | Mastermind only. Use the queued item's ID and expected revision. Refresh after a conflict. |
| `investigations.cancel` | Mastermind only. Supply ID, expected revision and reason. Active work drains and still incurs usage. |
| `research.record_finding` | Optionally request provisional attention with a structured escalation. A finding cannot validate a claim or confer a grade. |

Expected outputs are `report`, `implementation`, `experiment`, `replication`
and `integration`. For replication supply `replicates` and `reason`. For
integration supply `combine` with retained implementation IDs and inspect
each through `research.get_implementation`. Use `depends_on` for prerequisite
investigation IDs. Incomplete prerequisites block dispatch without a hold.

The default policy reviews completed work and grades. Set `on_completion`
to false inside `wake_policy` to suppress individual notifications, or give
related tasks the same `batch` for a single review after outstanding grades.
If nothing else can run, unreviewed results can still trigger one review.

Workers may supply an `escalation` object with a `category` of
`execution_blocked` or `invalidated_assumption`, an `affects` array of local
investigation IDs and a `reason`. The controller checks the assignment's
allowlist and affected work. Only one early request per investigation is
eligible, even across fresh request IDs. Inspect the returned `attention`
field for the disposition. A request never interrupts another agent.

### Agent build context

ARC stages up to 96 additional eligible files (2 MiB total) from the pinned
Git tree. Root build manifests come first, then module manifests, nearby
sources and tests. The controller excludes protected paths, links, binaries
and detected credentials. Use the repository tools for other eligible files.
The extra files provide local context only. The original task grant still
controls the patch and the grader receives its own reviewed inputs.

The shared subscription image contains the common development toolkit.
Research agents can inspect their generation with `environment.inspect`.
Use `environment.search` for approved tool versions and
`environment.request` for persistent additions. Supply exact package pins.
The controller checks the campaign registry grants before queuing a build.
The sandbox exposes installations only to research commands. Evaluators
continue to run from their separately approved, digest-pinned images.

The default Cargo target directory for a campaign with the Rust toolchain is
`/tmp/arc/target`. A verified vendor bundle supplies offline crate sources.
Build outputs in the Job's 256 MiB temporary volume are disposable. See
[environment operations](../runner/environment/README.md).

## Campaign data products

Use a reviewed worker JSON table for small results. A project can also provide a Python summary script in `.arc/products/<name>.py` or export immutable NDJSON snapshots to operator-managed storage. Each release or scheduled producer needs explicit authorisation. See [data products](data-products.md) for the input contracts, example manifest, query interface and limits.

## Owner-installed campaign evaluator

For the first evaluator on a paused GitHub campaign, chat can draft an offline Python comparator. The owner validates examples and explicitly installs the exact reviewed draft. This stores the grader in the campaign configuration and invalidates previous start approval. It does not publish a project package or grant network access. Existing operator grants and configured checks cannot be replaced through this workflow.

The draft contains one fenced `arc-evaluator` JSON block and one fenced `python` block. The JSON declares a `method`, 1–32 exact editable text `paths` and 3–12 synthetic `cases`. Each case contains `baseline` and `candidate` file maps and an `expect` value. Cover all three verdicts within the combined 32 KiB contract. Define `evaluate(baseline, candidate)` returning a dictionary with `verdict` and a nonempty `evidence` dictionary. Use `passed` for a verified pass, `failed` for failure and `measured` for inconclusive evidence. Only a pass can allow publication.

Treat the program as trusted grading code. Review the source and evidence assumptions before validation. Use the standard library and interpret candidate files as untrusted data. Never import or run candidate code. Do not include credentials or private holdouts in chat. Validation runs on the offline host executor. Grading runs in the network-isolated mounted evaluator image. Synthetic validation cannot certify independence or methodology. Keep external service integrations and protected evidence under the separate operator-managed project contract.
