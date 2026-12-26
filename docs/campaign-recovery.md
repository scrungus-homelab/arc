# Campaign recovery

Every subscription campaign uses the same incident ledger and dispatch
checks. Roll out controller, subscription and transfer images together.
Configure alert delivery only for an authorised relay and recipient.

## Behaviour

- A queued start keeps run intent while waiting for a writer. Cancel start, Pause and Stop invalidate pending intent. Raising the budget does not resume a campaign.
- The device probe sends a workspace-specific account fingerprint over the existing private channel. A different account requires an explicit start. No profile data goes to the dashboard or alerts.
- Transport failures back off from five seconds to fifteen minutes with jitter. A longer numeric Retry-After takes precedence. Recheck the original job across restarts. A dispatch journal entry prevents a second Job POST. Paid failures with verified usage and failed evaluator jobs keep their separate bounded retry limits.
- A publication attempt is recorded before contacting the signer. Only an exact match settles it automatically. A crash between recording the attempt and sending the request may require administrator review.
- Unverified usage remains held, even during a provider outage. A lost receipt is never proof of zero cost. The controller does not infer that GitHub access was revoked from a generic proxy error.

## Incident review

Use the authenticated dashboard for current state. For administrator alerts, match the stack and incident numbers against the controller database in that workspace. This query omits campaign content and credentials.

```sql
SELECT i.id, i.cause, i.operation, i.opened, i.checked, i.attempts,
       i.next_check, i.escalated, i.resolved, a.transition, a.status, a.due
FROM arc_incident i LEFT JOIN arc_alert a ON a.incident = i.id
WHERE i.resolved IS NULL OR a.status IN ('pending', 'claimed')
ORDER BY i.opened;
```

For unknown usage, compare the original operation, role, Job UID, workspace journal and signed or bound result before reconciling. For publication, inspect the original repository ID, expected base, candidate and branch history. Never push a replacement, waive a charge or delete a hold based on an alert. Pause before manual intervention. Alert acknowledgement only confirms queuing at the host bridge.

## Rollback

Disable alert pulls and stop the host timer. Pause and drain personal work before downgrading. Retain the database and all holds. Never run a controller predating the attempt marker against unresolved publication intents. Keep dispatch off while inspecting outstanding effects. Follow the [campaign upgrade checklist](campaign-standard.md) when permissions change. Rehearse with disposable data and verify the balances, queued starts, unknown receipts and prior writer before resuming.

## Rehearse the offline grant import

Run the importer from a trusted checkout against a private disposable restore. Supply the exact reviewed policy bytes and a matching trusted repository inventory. Check the digest against the deployment manifest independently. Keep both inputs outside Git.

```sh
python3 -m tools.import_campaign_grants "$POLICIES" "$PROJECTS" --digest "$REVIEWED_SHA256"
```

The default transaction rolls back, including schema changes. On a restore, use `--apply` twice. Expect zero changes on the second run. Compare ledger entries, approvals, run intent, messages, Git tips and operation receipts. An unconfigured objective stays unconfigured. A mismatch requires fresh review.

Keep the live database unchanged until the new controller and signer have passed read and publication tests with the migrated bindings. The import changes repository identity records used by chat and dispatch. Stop controllers and drain work before committing it. Never restart the old controller on new bindings.
