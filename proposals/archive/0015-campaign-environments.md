# 0015 — Autonomous campaign environments

**Status** Done · **Recorded** 2026-12-26 · **Date** 2026-12-25 · **Related** [0014 — One ARC runtime for every campaign](../0014-unified-campaign-runtime.md)

## Completion record

[ARC e723a76](https://github.com/scrungus-homelab/arc/commit/e723a7688468aba201bea0212ef22fe1ea3a9dbf) shipped through [fleet promotion 5cb6ba8](https://github.com/scrungus-homelab/config/commit/5cb6ba85ac6efa73ffa2d239d79f91897da26f74). The [release checks](https://github.com/scrungus-homelab/config/actions/runs/51976216791) passed. All three active and two suspended deployments converged. The shared Linux amd64 research image measured 1,019.2 MiB uncompressed.

Research agents can discover tools, request a persistent installation and yield while it builds. The host worker verifies the image and publishes it by digest. New operations use the activated generation. Existing operations keep their original pin. The cluster checks each derived image against a specific reservation, manifest and storage claims. The dashboard exposes progress, failure recovery and rollback.

### Verification

- 486 Linux tests passed. Disposable database rehearsals covered upgrades, waiting, checkpoint recovery, candidate activation, concurrent changes and rollback.
- An empty Go project passed an offline HTTP test. Two clean sandboxes ran Python imports and an npm test on the release base with cached locks and package downloads disabled. Obscura passed local preview, interaction and screenshot checks at 1440 and 390 pixels.
- Kubernetes admission dry runs accepted the bound Job and Pod and rejected missing grants and mismatched manifests, images and claims.
- The production worker activated a campaign-specific Rust toolchain and locked Cargo sources. All six project tests passed offline in the published image. All five campaigns retained their paused state, approvals, work counts and token accounting. Verification used synthetic turns and isolated probes. No paid research ran.

### Release boundaries

The installed catalog includes Go, Rust, Node and Obscura. Operators can add verified archives. Automatic package requests cover exact public Python wheel and unscoped npm versions within existing host grants. Discovery covers supported root manifests. The resolver locks its own inputs. Full transitive project lockfile reconciliation, nested workspaces, private registries, arbitrary source builds, package scripts and automated driver changes remain outside this release. Cargo vendor bundles need a matching verified lock digest. The original design below preserves the broader cases for future work.

## Original proposal

## Executive summary

Connect a repository and ARC prepares the tools and libraries its agents
need. Agents can add missing tools as research evolves. A verified change
becomes the default for future jobs in that campaign. Keep the common image
small and make tools discoverable even when installed on demand. The main
risk is letting untrusted package code affect ARC itself, another campaign
or independent scoring. Isolate builds and verify each release before use.

## Implementation tracker · 2026-12-25

The first isolated acceptance run started with a clean sandbox containing neither Go nor Node. It verified pinned archives, built separate userspaces, ran an offline HTTP test under Go 1.27.5 and a JavaScript test under Node 22.22.0. Two independent containers used the same Go image. Archive tests cover corrupt bytes, size limits, escape paths, links, special files and duplicate tools. The harness uses pre-fetched public inputs. It does not yet run through an agent request, MCP, Kubernetes admission or a production environment generation. No live campaign or grader changed.

The [builder and cold tests](https://github.com/scrungus-homelab/arc/commit/2e5c3d0616a0308e786952851cb2fd05342ecab2) are on main under `runner/environment` and `tests/environments`. [Generation storage](https://github.com/scrungus-homelab/arc/commit/72fbd2890e6337f1be1d291564fab2992fc7d1f0) records per-campaign build requests and evidence. Disposable PostgreSQL tests cover duplicate requests, failed retries, mixed proof rejection, tenant boundaries, stale activations and rollback without changing run intent or budget.

The schema deployed through ARC main `49ba76e`. All three running databases passed verification. No generation is active in a research job yet.

Next, connect a trusted source catalog and build service to the five agent operations below. A recipe digest needs immutable, retrievable inputs before an agent can submit a real request. Keep fetch, build, verification and publication authority separate. The builder currently handles bounded archive inputs only. The rollout still requires job pins, admission, UI, live migration rehearsals and removal of the global Rust stage.

## Decision

Let agents install the tools a campaign needs without asking an operator to
change ARC. Make the result a versioned campaign environment that every
research job uses. Keep ARC's own launcher, security controls and release
schedule common across the fleet.

A new campaign must be able to start from an empty repository, a cold cache
and a base image without the required specialist toolchain. A developer
adding a new language or CLI should never have to submit an ARC patch for it.

## Standard toolkit · decision 2026-12-26

Every campaign starts with the same useful development environment. Agents
can extend their campaign without changing anyone else's installation.
The following is the target design. The isolated builder and database
rehearsals above do not yet provide this experience in production.

| Lifetime | Contents | Who changes it |
| --- | --- | --- |
| Shared ARC base | Common developer tools plus the trusted ARC runtime | ARC release |
| Campaign generation | Installed packages, toolchains and utilities, pinned to a specific base | Agents through verified environment requests |
| Job workspace | Checked-out code, scratch installs, build output, browser profiles and temporary services | That job only |

### Keep the shared image small

Target **under 1 GiB uncompressed** for the complete shared research image
on each supported architecture, including Codex, its helpers and the sandbox.
Exclude only campaign-specific layers. Measure the sum of uncompressed image
layers once per distinct layer, report it and the change in release CI, and
flag growth above target for review. Count compulsory add-ons in this budget
even if delivered separately.

- Provide Bash, coreutils, findutils, grep, sed, awk, Git, diff, patch,
  ripgrep, fd, jq, yq, SQLite CLI, curl, wget, DNS and archive utilities.
- Provide Python with pip, venv and uv, Node.js with npm, GCC/G++, Make,
  pkg-config, time, procps and hyperfine. Use tracing only where already
  permitted. Keep language packages and build outputs out of the launcher.
- Resolve Rust, Go, Java, .NET, CUDA, scientific libraries, CMake, Ninja,
  LLVM, additional package managers and browser tools when needed. A
  repository can request a different compatible runtime version without
  replacing ARC's own interpreter or executables.

### Discover capabilities without installing every tool

Provide a compact MCP discovery operation, `tools.search`, to every agent
role. Return matching capabilities, short usage instructions, availability
(installed, provisionable, remote or restricted) and the next permitted
action. Load detailed schemas when selected. Keep `environment.search` for
finding actual package versions. Discovery never installs, spends or
grants access. Check role, workspace and campaign authority at invocation.

Include ARC research, knowledge, evidence, environment management and
repository tools in the catalog. Advertise documentation lookup through
Context7, web and paper search, GitHub issues, PRs and CI results, GRM
batch submission and monitoring, and browser testing. Use the existing ARC
bridge for remote integrations. Keep service credentials out of images,
scope queries to authorised data, and avoid forwarding private source to
public search or documentation services. A missing integration should
explain its prerequisite. A read-only chat can discover a capability without
gaining write access.

### Run browsers beside the application

When UI work needs Obscura, provision the pinned rendering CLI, matching
worker and runtime dependencies once in the campaign generation. Prefer
preparing them at setup when UI work is evident. The agent then starts its
preview and invokes Obscura directly in its existing container. Reuse a
job-local browser session for multi-step checks where useful. ARC starts no separate
Kubernetes Job per page, screenshot or interaction. A cold installation can require a
build and checkpoint. Warm invocations pay only local execution costs.

Verify loopback preview access, rendering, screenshots and interaction under
production sandbox settings. Keep the preview and browser in the same
permitted network context. Never grant general private-network access to
reach a preview. Use disposable profiles and keep only requested test
artifacts. If the sandbox cannot support this, report the specific blocker
before rollout. Keep project browser suites such as Playwright available as
campaign dependencies for target-browser verification.

## First run from an empty repository

Consider the objective “Build and test a Go HTTP service.” The initial planner
has repository tools and the objective. It can make a setup decision without a Go
compiler. It requests Go, a supported version range, the target architecture
and a smoke check. If the user left the language open, the planner chooses a
stack and records why. If the repository already has manifests or lockfiles,
ARC inspects them before planning and honours their constraints.

1. ARC records the request and checkpoints the plan. The planner can yield
   while provisioning runs. Waiting never consumes a model turn. A setup
   decision that needs inference counts against the existing campaign budget.
2. A resolver selects an exact version, verifies the upstream artifact and
   records its source and digest. A disposable builder installs the toolchain.
3. A fresh job with production sandbox settings compiles and tests a synthetic
   module without network access. ARC publishes the verified environment by
   immutable digest to the private registry.
4. ARC activates generation 1. The planner and worker see the same Go version.
   The worker can scaffold the module and tests within its authorised paths.
   Scaffolding and product commits still follow the usual review process.
5. When the worker adds a dependency, it can request a new environment against
   the proposed manifest and lockfile. The candidate and its evaluation use
   that exact generation. Rejected experimental dependencies stay out of the
   campaign default.

A blank repository needs a valid campaign grant and objective. It requires
no existing package definition, hand-built evaluator image or operator shell
session to prepare a development environment. Independent grading and
first-run authorisation still apply before research or publication.

## What gets versioned

| Owner | Responsibility |
| --- | --- |
| ARC release | Trusted launcher, agent bridge, credential handling, sandbox, resource and network enforcement |
| Product repository | Desired tools, dependencies, setup instructions, declared services and readiness checks |
| Campaign database | Requested and active generations, build status, authorship, lineage, selected defaults and operation bindings |
| Private registry and artifact store | Immutable environments, verified downloads, resolved lock records, build logs and provenance |

Use existing ecosystem manifests first. Reserve `.arc/environment/` in the
product repo for extra requirements. An optional `environment.toml` describes
tools and checks. An optional `Containerfile` or `setup.sh` handles custom
builds. A generated `environment.lock` records exact public inputs and
checksums. Private source references and credentials stay outside Git.

These files are untrusted build inputs. ARC must never import them into the
controller as executable Python or run them on the host. A narrowly scoped
environment request can be recorded before the first commit. Persisting its
definition to Git requires an authorised patch. A campaign with a one-file
write grant can still provision tools without gaining permission to edit
`.arc/`.

Identify a build by the canonical recipe, resolved input digests, relevant
source tree, base operating system, architecture, accelerator requirements
and builder contract. Record the ARC release separately. Deduplicate identical
requests within the permitted cache scope. A new ARC release can reuse a
compatible environment. A changed runtime contract triggers an automatic
rebuild and validation before dispatch.

## Install once, use in every future job

The unit of reuse is a **working installation**. A download cache speeds up
a rebuild but does not meet this requirement. Starting an unchanged job
must require zero package installs, dependency downloads or registry access
from the job. A cold node may still need to pull the verified image.

| Input | Default behaviour |
| --- | --- |
| Existing repository | Detect manifests, lockfiles, workspace roots and runtime constraints before the first job that needs them. Resolve and build automatically. |
| Agent requests a lasting addition | Extend the campaign's recorded requirements, verify a new generation and activate it automatically within the grant. Preserve prior additions on future rebuilds. |
| Proposed change to project dependencies | Build a candidate generation for that revision. Promote it with the accepted change only. Discard a rejected candidate from the default selection. |
| One-off experiment | Use permitted scratch space. To retain it, request a reproducible rebuild from declared inputs. Never snapshot the running job. |

For example, a research agent requests pandas and scikit-learn with an
import check. ARC resolves their dependencies and builds an isolated Python
environment. After activation a second agent can import both immediately.
A later request for a plotting tool preserves both packages. No human
approval is required for ordinary installs within the campaign grant.

- **Python** — Detect `pyproject.toml`, requirements files and applicable
  locks. Install resolved packages into a generation-owned virtual environment
  at its final path. Expose it to campaign commands independently of ARC's
  own Python environment.
- **JavaScript** — Honour `package.json`, workspace configuration and the
  selected package manager's lockfile. Materialise the installed dependency
  tree, local executables and required development dependencies. Make them
  available at the paths the project expects without masking source files,
  writing into the accepted tree or capturing them in agent patches.
- **Other ecosystems** — Preserve resolved toolchains and usable offline
  dependencies, including Cargo sources. Project compilation and tests may
  still run per revision. Keep writable caches and build output job-local.

Use read-only installed layers with disposable writable overlays where tools
require writes. Scope each installation to its project root. Resolve missing
locks once and record exact inputs. Respect existing locks and surface
incompatible requests rather than silently overriding project dependencies.
A package needed by shipped code must be declared in the product manifest
through its normal review path. A campaign-only helper can stay in the
campaign recipe.

Key reusable dependency layers by relevant manifests, locks, explicit
additions, runtime and native ABI, platform, base digest, build settings and
any source files actually consumed by installation. Unrelated source edits
must not force reinstallations. When ARC upgrades the base, automatically
recompose and verify each affected environment before using it. Reuse
compatible layers and rebuild affected ones. Never silently drop an agent's
persistent additions.

## Agent interface

Expose the same operations to the mastermind, workers and analist.

| Operation | Behaviour |
| --- | --- |
| `environment.inspect` | Show installed tools, versions, current digest, pending requests and failed checks. |
| `environment.search` | Find available packages and versions in approved source indexes for the target platform. Return source identifiers and integrity metadata. Never install a package or forward repository contents to an index. |
| `environment.request` | Submit tools or packages, version constraints, source or recipe, campaign or candidate scope, reason, expected check, parent generation and idempotency key. Return the existing build when appropriate. |
| `environment.status` | Report progress, verified outputs and a bounded, redacted failure with a specific remedy. |
| `environment.retry` | Retry a transient failure or submit corrected inputs as a new build. Preserve the original evidence. |

Support system packages, language managers, downloaded binaries, source
builds and custom toolchains. Avoid a fixed list of languages in ARC. Apply
policy to the source, integrity, permissions and resources requested.
Automatically resolve ordinary installs within the existing grant. An
untrusted source, host driver, privileged device or new secret requires a
specific decision. Provide an alternative when possible.

A campaign request can add, upgrade or remove an explicit requirement.
Record its author, reason, exact resolution and verification result. Show
conflicts with the project lock before activation. A candidate request must
identify the proposed source revision. Neither request changes the shared
image or grants permission to commit files.

## How jobs use a pinned environment

Publish a campaign userspace as an OCI image. Compose role-specific images
from that same digest with trusted ARC components at reserved paths. Record
the common environment digest and each final image digest. Verify both at
Job admission. The launcher must remain outside the control of the campaign's
PATH, startup scripts, package hooks and environment variables.

- For a given generation, the mastermind, workers, analist, diagnostics and
  build-capable chat jobs receive the same tools and dependency versions.
  Read-only chat remains read-only.
- Candidate execution uses the pinned environment. The trusted grader runs
  separately with protected tests, independent scoring and its own trusted
  executable paths. Pass inputs and results across a bounded interface.
  A campaign cannot replace the scorer through a package or wrapper.
- Compare baseline and candidate under the same environment. If a dependency
  change is itself the experiment, record the two digests explicitly and
  rerun controls before claiming an improvement.
- Databases and other daemons use disposable, version-pinned services with
  job-local data. GPU userspace must match available hardware and host drivers.
  A host driver update stays outside the builder.
- Controllers, identity services and transfer helpers never execute campaign
  tooling. They carry the environment identity where needed for verification.

If a required generation cannot be materialised, hold the affected work.
Never fall back silently to a generic image, a floating tag or a different
tenant's cache.

## Updates while a campaign is running

Use the state sequence `requested → resolving → building → verifying → ready`.
Activation atomically switches the campaign's active pointer after checking
the expected parent. Keep failed and superseded generations for diagnosis.

- Trigger resolution on first use, relevant file changes, explicit requests,
  missing-tool reports or a platform compatibility change. Check for updates
  periodically within declared version constraints. Keep exact pins fixed
  until the recipe or lock changes. Test upgrades before adoption.
- If two agents request different tools concurrently, coalesce compatible
  requests or rebuild the second against the winning generation. Never let
  the last writer silently discard an earlier requirement.
- Suspended campaigns record desired changes without waking up. Validate
  before the next start.
- If verification fails, keep the last known-good generation active for work
  it can satisfy. Roll back by changing the active pointer and retaining all
  evidence. Preserve paused, stopped and unapproved states throughout.

### Scheduling during a build

A build holds only the investigations that need it. For example, generation
3 is active and generation 4 adds a machine learning library.

| Work | While 4 builds | After 4 activates |
| --- | --- | --- |
| A worker already testing on 3 | Continue on 3 | Finish and evaluate against 3 |
| A new independent analysis using existing tools | Start on 3 | New reservations use 4 |
| A queued investigation requiring the new library | Wait without occupying a research slot | Automatically eligible on 4 if its requirements pass |
| Mastermind or analist | Continue eligible turns on 3 | Next independent turn uses 4 |

Extend `investigations.create` with optional `environment_requirements`.
Accept tool or package identifiers, version constraints and required checks.
An investigation can also reference an existing same-campaign environment
request. Persist the resolved requirements and request link on the
investigation. Preserve them across replanning and restarts. The controller
selects the image. Agents cannot supply arbitrary image references.

1. Before reserving work, filter the queue by the verified inventory and
   check results of the active generation. A missing requirement triggers
   or joins a build within the grant. Mark that investigation **Waiting for environment** and scan past it in priority order. Do not reserve model
   tokens, a worker slot or a GPU for waiting. If all work is waiting,
   sleep on build events without paying for a polling turn.
2. Under the same campaign lock used for activation, recheck eligibility
   and pin the generation, environment digest and role image digests in
   the operation at reservation. An unreserved item queued before an
   upgrade uses the active generation when eventually reserved. A job
   already reserved keeps its pin even if its Pod starts later. Verify
   the pin at admission. Candidate-only builds stay scoped to their
   proposed revision.
3. On activation or rollback, persist a wake event in the same transaction.
   Recheck affected requirements against the actual inventory, never just
   a higher generation number. A merged build may satisfy several requests.
   A ready but inactive campaign build cannot unblock a worker. Reconsider
   eligible work automatically through normal priority, approval, budget,
   capacity and run-intent checks. Reconcile missed events after restart
   and deduplicate repeated delivery.
4. On failure, keep unrelated work running. Show the affected investigation,
   missing requirement, build status and retry or correction needed. Bound
   retries. An environment wait alone is neither completion nor a reason
   to ask the user for a new research direction.

### Agent continuity and yielding

The mastermind and analist are continuing roles implemented as separate
turns. Keep the campaign history, evidence and role identity across turns.
Do not replace a running container. A new independent operation resolves
the current environment. An immediate planner-to-worker handoff within one
operation, its retries and its evaluation keep the original pin. If the
handoff needs tools absent from that pin, queue a separate operation
instead of launching an incompatible worker.

An environment request alone lets the agent continue its current work.
If it cannot progress, allow an explicit `yield_for_environment` turn
outcome referring to the request.

1. Seal a bounded checkpoint with investigation and source revisions,
   authorised working changes, completed steps, outstanding effects and
   continuation instructions. Exclude credentials, process state and
   scratch installations. Persist the wait and settle the turn receipt
   once before releasing its research slot. Keep unresolved charges under
   the existing reconciliation rules.
2. After a compatible activation, recheck the checkpoint, scope and source
   revision. If still valid, issue one fresh continuation operation linked
   to the original, restore its work and identify the available tools.
   If the inputs changed, replan against current state. Never replay an
   external write or a previously charged model call. The resumed turn
   consumes its own normal allowance.
3. Include a short change summary in the next agent context. Compare the
   pinned generation with the role's last observed generation or the
   originating handoff for a new worker. List additions, upgrades, removals
   or rollback, requester, reason and verification outcome. Give a fresh
   agent the current inventory when there is no prior generation.
   Collapse multiple activations into one relevant summary and link to
   `environment.inspect` for details. Do not start a paid turn solely to
   announce a change.

## Build isolation and cost

Run arbitrary installation commands in a disposable, isolated builder.
Allow root inside the build sandbox when necessary. Deny host mounts,
container sockets, cluster credentials, production secrets, model sessions
and access to other tenants. Keep registry push authority in a separate
trusted publisher. Use a restricted fetch service for public artifacts and
scoped private dependency access. Never pass registry credentials into
package scripts. Verify downloaded bytes before use.

Bound CPU, memory, scratch storage, build duration, download size, retries
and concurrent builds. Track build resource use independently from model
tokens. Use tenant-scoped caches by default. Share only verified public
artifacts that contain no project material. Retain generations referenced
by active work, reproducibility records and rollback policy.

## Replacing the shared Rust workaround

[ARC 4af2167](https://github.com/scrungus-homelab/arc/commit/4af21673a196b1e296ddbe4d50e877a47d826764)
added a global Rust toolchain and preflight checks alongside reusable
workspace changes. The separate Cargo cache experiment was shelved before
publication. Its dependency layer remains in the private registry. The
isolated six-test run demonstrated that the locked dependencies were
sufficient. It did not demonstrate automatic provisioning.

1. Inventory the actual tool and dependency requirements of every existing
   campaign. Resolve each from its own pinned inputs. For the original Rust
   campaign, derive dependency versions from its own Cargo lockfile and
   repeat all six tests in a fresh sandbox with no registry access.
2. Verify a non-Rust campaign and a cold, empty repository without Rust
   installed. Compare grader results, grants, job admission and charges with
   the previous release. Keep the generic pinned repository reader, protected
   file exclusions, independent edit validation and bounded scratch storage.
3. In one fleet cutover, remove the Rust stage, global Cargo environment
   variables, mandatory Rust probes and Rust-specific prompt advice from
   `runner/native/Containerfile.subscription`, `arc_lab/controller/session.py`
   and `arc_lab/controller/live.py`. Move project instructions to the owning
   repo. Keep the shared launcher language-neutral. Update `docs/projects.md`
   and add a CI regression against product-specific defaults.
4. Verify all running and suspended deployments. Retire the temporary
   dependency layer only after checking references and rollback retention.
   No permanent compatibility mode or per-campaign opt-in remains.

## Implementation and acceptance

| Stage | Required evidence |
| --- | --- |
| 1. Resolve and build | Empty repo and cold cache, no Go in the base image. An agent requests Go, scaffolds a module and passes a test. Repeat with no language specified and a second ecosystem. |
| 2. Bind and verify | All research roles bound to a generation report its exact environment digest. Warm builds reuse verified inputs. A missing binary or corrupt artifact prevents dispatch. A custom grader stays independent. |
| 3. Update and recover | Mid-task install, conflicting requests, candidate-only dependency, stale activation, interrupted build and rollback. No repeated charges, duplicate publication or lost work. |
| 4. Prove isolation | Reject a malicious build script, cross-tenant cache read, credential capture, hostile PATH and attempted override of trusted scoring. Demonstrate bounded failure and a useful remedy. |
| 5. Migrate and delete | Rehearse twice on disposable copies. Verify the original Rust tests, unrelated projects and an empty workspace. Remove global toolchain assumptions and confirm fleet convergence with zero unintended starts. |

### Required toolkit and reuse tests

1. Report the uncompressed shared image size, run the base tool probes and
   verify discovery from both a research agent and read-only chat. Check
   restricted operations are denied at invocation.
2. Start from a locked Python and JavaScript fixture. Have an agent add a
   Python package and an npm development tool. Start two fresh jobs with
   empty writable caches and package networks disabled. Run imports, a local
   npm script and tests. Assert no install or download commands ran. Repeat
   after an unrelated source edit and a compatible base upgrade.
3. Change a lockfile on a candidate. Prove rejection preserves the active
   installation, acceptance promotes the tested one and rollback restores
   the prior compatible pair. Check concurrent additions survive and a
   second campaign cannot see them.
4. Provision Obscura once. In a fresh sandbox, serve a local fixture, interact
   with it and capture desktop and mobile screenshots. Assert the agent Job
   UID stays the same and no browser Jobs or repeat installs occur. Record
   cold provisioning time separately from warm browser latency. Verify
   unrelated private hosts remain inaccessible.

### Required scheduling and recovery tests

1. Hold a build open with a dependent investigation first in the queue.
   Dispatch an unrelated worker on the old generation. Check zero research
   reservations for the waiter and zero polling turns when all work waits.
2. Race reservation with activation and delay Pod creation. Verify the
   recorded pin wins, including immediate handoff, retry and grading.
   Run the mastermind and analist across the upgrade. Check their next
   independent turns retain context, use the new digest and see the delta.
3. Yield after a working edit, restart the controller and deliver the
   activation twice. Verify one restored continuation, one original charge,
   no repeated side effects and no lost edit. Change the source revision
   in a second run and verify replanning.
4. Exercise failed, inactive, superseded and rolled-back builds. Only a
   verified matching activation releases the wait. A campaign paused,
   stopped, suspended, over budget or missing approval never auto-starts.
   Confirm an eligible running campaign resumes without operator action.

Show installed tools, pending changes, build progress and actionable failures
in the campaign UI. Keep raw hashes and build history in diagnostics. Offer retry,
review of a requested permission and rollback only when relevant.

**First implementation task** Build the empty-repository acceptance test
before adding another tool to a shared image. The proposal is complete when
the cold start, toolkit, reuse, scheduling and migration tests pass through
the real provisioning path.
