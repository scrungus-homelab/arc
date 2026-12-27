# Working on ARC

## Public documentation

Follow the [public documentation style guide](docs/public-documentation.md) when updating `website/` alongside user-facing changes. Lead with the reader’s goal, show one realistic example and explain what ARC handles and what the reader controls. Keep operator runbooks, internal plans, credentials and deployment details outside the site. Fictional scenarios can illustrate verified behavior. Use bundled synthetic examples for commands and measurements.

For every user-facing feature, include the affected public pages in the same PR. Verify controls against the current UI and describe permissions, costs, limitations and recovery where relevant. Run `python3 tools/check_public_docs.py` and check links with `mint broken-links` from `website/`. The automated audit samples entry points. Check the actual user journey too.

Run `python3 tools/update_reference.py` when CPU fixtures or methods change and commit the generated `website/experiments.mdx`. Check navigation in `website/docs.json` and run `mint validate` from `website/` before publishing.

Use the [production roadmap](docs/production-roadmap.md) for remaining implementation work, acceptance tests and campaign approval gates.

For Kubernetes research campaigns, follow the [campaign onboarding runbook](docs/campaign-onboarding.md). Verify the GitHub App installation and repository scope before execution and obtain separate first-run approval.

ARC is a shared research framework. Keep a clean checkout usable with the bundled synthetic CPU experiments and no external project installed.

## Ship every feature globally

Never introduce a feature flag, compatibility mode or opt-in execution path for a new ARC feature. This includes switches hidden in environment variables, Helm values, stored defaults or checks for tenant, campaign age, import history or evaluator type. A flag that defaults to on is still a flag.

The explicit exception is [operator debug mode](docs/debug.md). It records one workspace for a bounded diagnostic session and defaults off. Keep it independent of research behaviour, permissions, accounting and campaign configuration. Only enable it with operator authorisation. Treat every archive as sensitive.

Update existing campaigns automatically. Include migration, removal of superseded behaviour and tests for existing and new campaigns in the same change. Preserve user intent, access controls, spending limits and historical evidence. Follow the [feature checklist](DEVELOPMENT.md#shipping-a-feature) before merging.

## Decide where a change belongs

- Put reusable scheduling, accounting, execution, evidence and Git workflow changes in ARC. Use synthetic inputs for framework tests.
- Put domain logic, prompts, task catalogs, evaluators, benchmarks, campaign migrations and their tests in the product repository under `.arc/`. Keep project names, campaign IDs, product revisions and local machine paths out of framework defaults.
- If a change spans both repositories, define the smallest shared interface first. Test it with a synthetic project, then run the affected projects against the same ARC revision. Document interface changes in [the project API](docs/projects.md).
- If a campaign has no known owning repository, identify its owner before moving its artifacts. Preserve outstanding review work until its replacement is verified.

Use mounted-v1 for new deployments. Verify the evaluator applies the
[network filter](docs/projects.md#mounted-evaluator-isolation) before accepting
files. Check both image admission and socket denial in the target namespace.
Follow the [release checklist](docs/controller-validation.md) and keep controller,
subscription and transfer images on a common revision. Record the scope of each
rehearsal and keep campaign approvals separate from release approval.

## Code map

- `arc` and `arc_lab/cli.py` dispatch commands. `arc_lab/core.py` owns SQLite state and evidence blobs.
- `arc_lab/project.py` loads the approved Git revision of a project's `.arc/project.json` and `.arc/project.py`. The package supplies `run` and `evaluate`. It executes with controller privileges. Never load evaluator code from a worker's candidate checkout.
- `arc_lab/bounded_loop.py` coordinates planning and worker decisions. `arc_lab/accepted_tip.py` journals accepted commits. `arc_lab/research.py` handles synchronization and production proposals.
- `runner/` contains execution environments and fixtures. Keep credentials on the controller and preserve isolation, resource bounds and receipt checks when changing a backend.

## Research workflow

For campaigns using the research controller, keep one writer per product repository and one persistent `arc/research` branch. Workers submit scoped changes through the existing acceptance and grading path. Only the controller publishes accepted commits.

When making ordinary product changes, use the project's normal review process. ARC polls product `main` on resume and before planning. The mastermind can merge, adapt, delegate an eligible conflict or defer it. Keep reviewed and integrated revisions distinct. Changes to the project package require separate review and registration before activation.

Production promotion requires fresh checks and a benchmark against current `main`. The local proposal workflow opens a draft PR from a fixed snapshot for human review. Kubernetes draft publication requires separate operator authorization and a repository-scoped PR credential. Never treat a measurement alone as approval or automate a production merge. See [research integration](docs/research-integration.md).

## Validate changes

For live testing, use a [temporary branch workspace on the deployed ARC cluster](docs/previews.md) by default. Build the agent’s reviewed candidate commit on current main, verify the running revision, and use fresh state with a synthetic target. An ordinary personal workspace follows the fleet release. Selecting a product branch does not change the ARC runtime. Keep unit tests and scripted replays local. If a preview lacks access or parity, report the gap and keep the live test paused. Never silently substitute a local deployment, change the shared release, copy a live profile or start a paid benchmark without authorisation.

For every change that affects the UI, use the `$obscura` skill to exercise the affected flow and inspect desktop and mobile screenshots. For bug fixes, reproduce the issue before the change and verify the fix afterward. If the DOM and screenshot disagree, cross-check in the target browser. Run the existing browser tests as well. Report what you verified and any checks you could not complete.

Run from the ARC root on Linux with Git, Python 3.11+ and `libseccomp.so.2`. Use disposable state for tests and smoke runs.

```sh
export ARC_HOME="$(mktemp -d)"
python3 -m unittest discover -s tests -v
./arc setup cpu --jobs 1
./arc job "Compare repeated key lookups" cpu lookup@1
```

For interface changes, use an external `ARC_HOME` and reviewed project commits. Register each project in the same home and check the binding with `./arc project inspect NAME`. Follow each project's instructions for runtime dependencies and evaluator tests. Report skipped tests and distinguish smoke measurements from promotion evidence.

## Deployment and recovery

Before changing a running campaign, identify its actual launcher, framework checkout or image, registered project revision, state directory and executor. A merge to ARC or a restart of a Kubernetes worker does not update a pinned controller. Check revision compatibility and rehearse migrations on a disposable copy before resuming.

Preserve the campaign database, accepted Git store, receipts and budget ledger together. Reconcile pending work before retrying. Keep live launches, budget changes and deployment operations separate from routine tests. See the [operator guide](docs/operator-guide.md) and [development notes](DEVELOPMENT.md).
