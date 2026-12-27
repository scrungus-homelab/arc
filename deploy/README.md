# ARC fleet

The site supplies one Argo CD Application pointing at `deploy/fleet` on a reviewed ARC commit. Its Helm values hold the registry, component digests, repository URL, approved project bindings, ingress settings and network addresses. Keep site data outside this repository. Kubernetes secrets stay in their own namespaces.

The fleet chart generates the owner, router and management Applications, the personal AppProject, the generator reference and the personal ApplicationSet. All children use the same Git revision.

| Chart | Responsibility |
| --- | --- |
| `stack` | Controller, database, workers, provider and workspace policies for each owner or personal namespace |
| `management` | Inventory, provisioning, identity bindings and the workspace generator |
| `router` | Authenticated dashboard routing, GitHub App bridge, publication service and ingress policies |

The generator supplies only the workspace ID, operating mode and TLS generation. Personal controllers never receive owner publication grants. The owner reservation list and router projects are derived from the same reviewed bindings. A suspended workspace takes the current images with zero replicas.

All controllers require `apiPeers` for the Kubernetes API. The stack chart allows DNS, the local PostgreSQL cluster, the Git bridge, the API and scoped workspace transfers. The chat rule adds a separate route to the inference job. Rendering only the chat rule would isolate the controller from its other dependencies. Login stays personal and the GPU transfer route requires GRM.

Run `PYTHONPATH=.:tests python3 -m unittest test_deploy_fleet test_personal_stack` with Helm and PyYAML installed. The synthetic tests render the child charts, check revision and credential boundaries and reject ambiguous grants. Before deployment, also render the pinned revision against the private site values and check server admission. Keep application names and namespaces stable across upgrades.

## Test a runtime on one registered workspace

For live tests of ARC that need normal web access, GitHub or a paired account, use a dedicated registered test workspace. It keeps its identity, repository permissions, subscription, persistent database and dashboard URL. The test code receives the same access as that account. Never use a normal user's workspace or run an unreviewed fork. Use an isolated installation for changes that need fresh state or affect infrastructure, identity, permissions or database migrations.

The site operator can supply one `workspaceRelease` entry in the private fleet values. It selects an immutable runtime build by exact personal stack ID. It contains only these fields.

| Field | Required value |
| --- | --- |
| `stack` | Existing personal workspace reservation |
| `release` | Full reviewed ARC commit SHA |
| `controllerImage` | Controller digest, also used by the provider |
| `subscriptionImage` | Subscription digest |
| `workspaceTransferImage` | Transfer digest |
| `checksImage` | Evaluator digest |

The ApplicationSet selects these five runtime values only for the named workspace. Every chart still comes from the fleet revision. The owner, management services and router receive no overrides. Operators control this through the site repository. A user, agent or campaign cannot choose a runtime branch.

1. Verify account ownership, GitHub selection, subscription status, idle jobs and campaign approvals. Use synthetic data. Preserve existing receipts and accepted Git history. Record who will restore the workspace and when in the private handoff.
2. Build all four images from a clean reviewed commit on current main. Use a trusted, isolated build host. Verify digests and revision labels. Require unchanged stack chart, database migrations and shared services. Check both upgrade and return against disposable state.
3. Use the site's release tooling to prepare the pin, render both identities and check server admission. Confirm the other generated Applications are unchanged. Obtain approval for GitOps activation. Keep identity and credentials in place. Never edit a generated Application directly.
4. Verify the live chart revision, runtime revision, controller and provider digests, job images and dashboard access. Recheck repository reads through the normal controller. Confirm budget controls and recording scope. Obtain separate approval before paid work.
5. To return, pause and drain, reconcile receipts, remove just the expected workspace pin in the latest site config and verify the current fleet release. A pin persists across fleet updates until removed. Removing it cannot undo data changes.
