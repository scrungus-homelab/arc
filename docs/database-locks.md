# Concurrency and recovery in ARC

A lock protects a decision that could change before a write commits. A reader displaying a snapshot does not need to reserve the next decision. Unique constraints enforce identities and idempotency even when a process dies.

## Controller lock review

| Area | Serialization required | Work outside the critical section |
| --- | --- | --- |
| Schema and legacy migration | Transaction advisory locks serialize schema changes and legacy enrollment. The numbered migration ledger records each step in the same transaction as its changes. The frozen schema and historical repairs run once. Startup still rejects incompatible active work. | Runtime traffic uses the migrated schema. |
| Controller leadership and recovery | A session advisory lock elects the dispatcher. The generation row fences stale leaders before state transitions. Chat has a separate session lock for its single workspace worker. | Inference and Job observation never need a generation row lock. |
| Campaign commands, enrollment, configuration and qualification | Request IDs serialize duplicate deliveries. Campaign rows protect intent, revision, approval, budget and bindings. Repository advisory locks serialize competing claims before a row exists. | Plain inspection, history and editor reads use snapshots. |
| Scheduling, saved plans, live and native execution | Lock the campaign before work. Lock the selected frontier or claim when assigning it. Use SKIP LOCKED for independent eligible work. Recheck admission after waiting. | Collect snapshot inputs, release the transaction for Git reads and recheck leadership, intent, approval and inputs before saving. Dashboard reads batch active work and capacity across campaigns. |
| Dispatch, handoff, research MCP and publication | Persist one dispatch intent per attempt. Serialize workspace state, turn budgets and write permissions. Check the campaign first when a transition also touches work. Keep the final approval fence during a publication that must exclude a concurrent pause. | Research MCP checks access before Git reads, releases its locks for I/O and verifies the turn and grants again before returning data. Never replay a remote write after an ambiguous outcome. |
| Graph, proposals, evolution and knowledge import | Campaign revision guards mutations. Lock only the claims, measurements, decisions and frontier rows being changed. | Preview and inspect imports before taking the apply lock. Revalidate revision and scope at apply time. |
| Secrets, catalog, incidents and alerts | Serialize secret version changes with grant changes, catalog refresh claims, incident state transitions and alert delivery claims. Bounded queues skip locked entries. | Listing, model discovery, notifications and external delivery happen outside the claim transaction. |
| Chat setup and budget | First open may create a thread. Sending, cancellation, draft attachment, increasing a reservation and charging a receipt need serialization. Take campaign, then thread, then message. Use NO KEY UPDATE when identity is unchanged so foreign key checks can proceed. | Existing conversation polling, repository reads, token observations, text streaming and rendering. |
| Local journals | SQLite transactions and profile file locks protect identity changes, one paid operation and its recorded receipt. The provisioner serializes directory reconciliation in its own SQLite database. | Neither the dashboard nor the controller needs the worker's local journal lock to display chat. |

For a write touching multiple rows, take the parent lock explicitly before a join that may lock children. PostgreSQL can choose a different join order. Foreign keys also take implicit key-share locks, including during an update that follows an earlier update in the same transaction.

## Chat failure boundaries

1. Admit a request and reserve budget. Persist the Job name, pinned image and Job and Pod UIDs before sending a prompt. A request in preparation has no paid dispatch yet.
2. Check a read capability before and after retrieving a repository page. Hold no database lock over Git. The observer batches source events and coalesces partial text on another connection. An abrupt shutdown can lose the most recent unflushed display updates. They never determine charges.
3. Read cancellation and allowance on worker pulses. Only new usage with little headroom triggers a serialized balance check for more tokens. Unchanged pulses do not lock the campaign. Only real turn activity renews the worker inactivity timer.
4. Save the final answer and receipt together before charging. A replacement controller settles a saved delivery first. The request identity makes charging idempotent. Retry aborted database transactions only. A missing receipt retains its hold.
5. After disconnection, the worker waits up to two minutes for an authenticated scheduler. The scheduler verifies the original Job, Pod, TLS identity, request and thread and rebuilds the pinned repository view. It never resends the prompt. If the Job has exited, only a receipt lookup is allowed. An idle service checks each unresolved turn once. Operators can request another lookup. A missing or invalid result leaves the hold intact. A killed worker without a durable receipt cannot be resumed.

The PostgreSQL tests in `tests/test_campaign_chat.py` deliberately overlap a blocked repository read with progress and polling, abort a charge before commit, and replace a controller on a live socket. Run them with a disposable database. The socket test uses a synthetic Codex reply and simulated Kubernetes transport.
