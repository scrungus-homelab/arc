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
