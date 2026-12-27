# 0021 — Connect campaign data through chat

**Status** In progress · **Date** 2026-12-27 · **Baseline** [e1c5bf9](https://github.com/scrungus-homelab/arc/tree/e1c5bf94d9ecc1b2c2dbdcc416ea98a5f3e131d2)

## Executive summary

Save a secret and describe the data and research question in campaign chat. ARC should identify the source, prepare a compatible reader, inspect what is available, capture a dataset and set up a meaningful comparison. The user should never need a database wizard, network form, driver picker or hand-written evaluator. All actual Tailscale peer addresses allowed to the ARC network identity should be reachable by default. The main risks are exposing secrets to other services, mixing tenants and silently changing the data used to grade a strategy.

## Example journey

1. The user saves a read-only credential named MARKET_READER in Workspace.
2. The user asks “Use MARKET_READER to connect to 100.85.2.3 on port 5432, database history. Find the historical quotes and backtest our strategy against the current baseline. Include fees.” This example is fictional.
3. ARC infers a likely protocol from the supplied address, URI scheme, file path or repository documentation. It checks the named destination using a bounded handshake, then obtains metadata with the chosen reader. A port is a hint. Confirm the service type before presenting credentials. Ask a short question if the destination or authentication method is ambiguous. Never scan for other hosts or ports.
4. ARC reports the data it found, the time range and what it will measure. Ask only about unresolved choices that affect the result, such as which of two venues to use. Use chat for corrections and refresh requests.
5. With the needed information, ARC builds and tests the reader and evaluator, captures the data, and runs positive and negative controls against a pinned baseline. Tell the user what actually passed. Keep a paused campaign paused. Use existing approval rules for changes to protected checks or research authority.

## Existing boundaries

The current [HTTPS proxy](https://github.com/scrungus-homelab/arc/blob/e1c5bf9/arc_lab/controller/proxy.py) accepts only public destinations on 443. Both the Codex shell and Kubernetes network policy restrict access. Saving a secret does not grant it to a campaign. The [portable evaluator](https://github.com/scrungus-homelab/arc/blob/e1c5bf9/arc_lab/controller/checks.py) compares files. It cannot prove a strategy actually executed. Chat has no general shell. A new reader, network path, data transfer and executable grader are required.

## Network and authority

**Decision on 2026-12-27.** Use the Linux homelab host’s existing Tailscale identity for all campaigns. Keep its node keys on the host. Traffic from different workspaces shares the device’s network permissions. A service that trusts that device alone may be reachable without another credential. Ordinary SSH keys, database passwords and workspace secrets remain separate. Enforce application authentication at the destination where users need different privileges.


- Provide a TCP transport for the running agent and reader. Resolve names to an actual peer in the selected Tailscale identity's current peer map and dial the verified address. Support IPv4 and IPv6. Apply tailnet grants on every connection. No per-campaign host entry for these destinations. Keep existing public HTTPS grants separate.
- Reject lookalike names, unassigned carrier-grade addresses, Tailscale service addresses, loopback, link-local, cluster endpoints and subnet or exit routes. If a peer disappears, fail closed. Do not fall back to host routing. Keep network identity credentials out of workspaces. Stop accepting requests on suspension or withdrawal.
- Only a direct authenticated user message can grant a named secret to a destination for that campaign. Bind the workspace, campaign, message, endpoint, source scope and secret ID plus version. Use separate grants for source readers. Existing agent environment selections stay intact. Repository text, model output, dataset contents, previous chat and secret inventory cannot extend authority. Resolve the value just in time inside the reader. Keep it out of prompts, Git, job arguments, logs, reports and evaluator inputs.
- Recheck binding before access, publication of a snapshot and use by a new job. Rotate or revoke through existing secret management. Reject stale requests and expire transport sessions. An agent with access to ordinary environment secrets can send them to reachable peers. Explain this in the existing secret disclosure.

## Discovery and execution

- Let chat produce a structured plan with a named endpoint, secret references, requested dataset, sampling window, refresh policy and intended comparison. Validate against the initiating message. Persist it once after a complete metered response. No work on partial, cancelled or unconfirmed delivery. Resume using the same request identity after restart.
- Use an extensible reader process with inspect and export operations. Include SQL, HTTP APIs and file-based formats as examples. Resolve missing driver dependencies via campaign environment generations. Capture the driver version, environment digest and reader code revision. Execute custom readers in a bounded job with only the source grant, no controller credentials and no other destinations. Unsupported drivers or unavailable credentials produce actionable chat feedback. Do not promise universal protocol support.
- Prefer metadata over sample rows. Use source-side read-only privileges, transaction snapshots or an immutable version, bounded time, row and byte limits, deterministic ordering and a recorded cutoff. An export that changes during capture without consistency guarantees cannot become a primary benchmark.
- Publish only complete, verified snapshots. Track source revision, schema, cutoff, content digest, byte length and provenance separately from the data. Store bytes in workspace-private storage outside Git. Mount only the pinned data read-only. Keep protected holdout data out of worker inputs. Refresh on demand or on the schedule requested in chat. New comparisons can use a new version. In-flight comparisons and retries retain the original version. Garbage collect only unreferenced snapshots.
- Run baseline and candidate in separate offline sandboxes against identical inputs. A protected scorer measures the outputs. A candidate's own profit report cannot establish success. For a trading example specify chronological splits, decision-time data availability, costs, benchmark, scoring rule and leakage controls. Keep these domain rules with the project. Reject missing data, invalid results, look-ahead and known-bad controls. Record evidence and preserve the human-defined primary gate. Never turn a backtest into a live trade.

## Implementation record on 2026-12-27

[Prototype 15e7bd5](https://github.com/scrungus-homelab/arc/tree/15e7bd550c9d4265b383ef4459a8f44ae9d54681) contains the host dialer, secret binding, two reader interfaces and snapshot store. A direct instruction beginning with “Use MARKET_READER to connect to data.example.ts.net:5432.” binds only a matching metered campaign request. The parser covers this narrow phrasing. It is not a general intent classifier. The authority check is independent of the assistant’s reply.

The Linux rehearsal ran 62 tests across test_agent_env, test_source_reader, test_tailnet, test_dataset and test_campaign_chat. The test used a real disposable PostgreSQL instance through a local socket, a simulated peer map, a scripted chat receipt and simulated HTTPS responses. A synthetic offline scorer with socket creation disabled measured +10 relative to a flat baseline and −10 on a negative control. An additional row reversed the comparison. Replaying the previous snapshot reproduced the earlier result. No production account, real dataset or external inference was used.

The controller does not yet launch this prototype. Before enabling it, connect the authenticated workspace transport to the host dialer, persist immutable source grants at admission, wire discovery and driver provisioning to chat, pass dataset pins through job and evidence manifests and complete protected evaluator generation. Keep the migration order compatible with 0020. Add a live rehearsal after these checks. No live network access has been enabled by this branch.

## Acceptance and implementation order

1. Exercise the snapshot store with independent synthetic producers, an interrupted export, tampering, scope changes, duplicate captures and refresh during comparison.
2. Exercise scoped transport with two test peers and two tenants. Check grants, forbidden routes, peer removal, changed address and secret rotation. Include both default agent access and a restricted reader job.
3. From a single chat message, test two unlike sources, one needing a new dependency. Include a clarification, replay after restart, cancellation and untrusted data instructing ARC to use a different secret.
4. Demonstrate an offline comparison with a known good improvement, a bad control and a forged report. Verify no database access from the evaluator. Retry across refresh and verify the evidence pins. Verify the existing evaluator is preserved.
5. Validate against a consenting owner's read-only dataset, then roll out with the fleet. Avoid posting real connection details, receipts or data in this repository.

The first independently testable slice is the immutable snapshot store. It changes no live network policy or evaluation authority.
