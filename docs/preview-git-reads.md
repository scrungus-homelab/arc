# Grant a preview temporary Git read access

Use this for an operator-controlled ARC preview and a dedicated synthetic repository. A preview has a separate workspace ID and no entry in the personal account directory. Pairing Codex does not give it GitHub access.

The source reader and its chart must both include preview lease support. The operator needs permission to inspect the preview, the authorised source identity and the GitHub App selection, and to manage the single reader lease in the router namespace. A preview or worker cannot issue its own lease. Confirm the cluster, approved candidate image, reservation, account link, GitHub installation, numeric owner and repository IDs, and intended refs before proceeding. Stop other writers. Keep this record in the private operator handoff.

## Rehearse and issue

Set `state` to the preview reservation directory and `source` to the enrolled personal workspace ID. Use the canonical lowercase repository name. The following Bash command checks the live preview and selection, then submits a server dry run. No credential or verifier is printed.

```bash
kubectl config current-context
lease=(python3 tools/preview_git_read.py "$state" --source "$source"
       --repository "$repo" --repository-id "$repository_id"
       --owner-id "$owner_id" --seconds 900)
"${lease[@]}"
```

For an approved test, run `"${lease[@]}" --create` once. This creates an immutable Secret. It cannot replace or renew an existing grant. A missing or expired grant denies access. The maximum duration is one hour. Allow time for the projected volume to update. Never print or copy the preview's bearer, the source workspace's upstream secret or an installation credential.

The reader recognises the preview's existing repository-specific request header by its digest. It checks the active personal binding, numeric GitHub owner, repository ID, name, installation, current inventory and expiry on every selection. It rechecks the selection before GitHub transport. A registered personal route always uses its ordinary authentication path. The lease allows Git ref discovery and fetch for the selected repository. It confers no web route, publication, draft, push or campaign approval. Git access covers all readable refs in that repository. Keep hidden workloads and grading data elsewhere.

## Verify and revoke

Use the normal controller repository client from the preview itself to compare remote refs and the pinned tree with the approved source. Exercise normal and full reads for each role. Check unrelated repositories remain inaccessible. A dry run, a separate workspace's successful fetch or an imported Git bundle alone cannot establish this. Resolve stale inventory and missing role reads before starting any model work.

After testing, check the Secret's preview label and UID against the private handoff. Delete only that lease. Allow for projection delay and verify new preview reads fail. A running fetch can finish. Expiry is checked by the reader even when the volume is stale. Keep the original personal route and GitHub installation intact. Retire the preview separately. No publication or campaign is started by this procedure.
