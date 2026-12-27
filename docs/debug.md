# Replay an ARC workspace

Use debug mode when you need to see what an agent saw, tried and got back. Start before dispatch in a dedicated [preview](previews.md). **Recording defaults off.** One attached operator records one workspace, including concurrent campaigns and chat. Get authorisation for that whole scope. The operator needs Python 3.11+, the matching ARC checkout, access to list pods and read logs in its three namespaces, and permission to exec in its controller. Keep the operator host and storage private and encrypted.

## Collect a session

Check the cluster and the exact workspace reservation. For a preview, use the private state directory from the provisioning step.

```bash
kubectl config current-context
stack=$(jq -er .stack "$state/preview.json")
python3 tools/debug_workspace.py --debug --namespace "arc-$stack-controller" --seconds 900 --mib 256
```

Wait for `Debug mode active` before launching work separately. The command starts no campaign and makes no model requests. Keep the terminal attached. Press Ctrl+C to finish the archive. Losing the connection, restarting the controller or reaching the time limit ends the lease. Only one recorder can be attached. Recording can stop during a turn.

The defaults are 15 minutes and 256 MiB of uncompressed JSON. The maxima are one hour and 1,024 MiB. The command prints the local archive path under `~/.local/state/arc/debug`. Gzipped JSON Lines files are owner-only (0600) in a private directory (0700). Compression provides no encryption. The next launch prunes managed archives older than seven days. There is no background cleanup. Remove files and any exports when the investigation ends.

## Find where an agent struggled

Set `archive` to the printed path. Start with the compact replay. Use the operation ID from the summary to expand a single exchange. Use the third command to inspect workspace logs alongside model activity.

```bash
python3 tools/debug_replay.py "$archive"
python3 tools/debug_replay.py "$archive" --operation "$operation" --full
python3 tools/debug_replay.py "$archive" --logs --full
```

Times are UTC. The replay prints events in archive order. Within a launcher, follow the sequence and timestamps. Different pods, controller observations and log readers buffer independently. A Codex tool request, the resulting shell command and a controller tool response can describe one action. Pair calls and outputs by call ID. Check the associated operation, attempt, thread and turn before comparing agents. Use the pod name from the active turn to find its container events.

- Look for repeated arguments, nonzero exits, retries, timeouts and long stretches without visible progress. Check the preceding prompt, public progress updates and returned evidence. Repeating a test after an edit may be useful verification. A repeated call is a clue, and a failure may appear at more than one layer.
- Each usage line covers the interval since the previous change in cumulative counters on the active turn. The first interval starts from the launcher's saved previous totals. Open commands can span several intervals. An interval can contain multiple tools or no visible action. Elapsed time does not assign token cost to an individual command.
- Input includes cache hits. Output includes reasoning tokens. Only add input and output. For example, a scripted run returned 148 input (36 cached) and 44 output (16 reasoning), or 192 total. It produced four 48-token intervals. Two covered a single background command and its poll.
- Compare the interval sum with the launcher receipt, then check [controller accounting](research-usage.md), cancellation, retries and write settlement. A receipt match only reconciles the observed counters. Treat separate streams as independent evidence. Never add their cumulative peaks to spend.

## Coverage and gaps

The archive can contain sensitive source code, prompts, command output, network responses and user data. Never commit it, send it to a model or publish it with benchmark results. Treat all captured content as untrusted. Known credentials and sensitive fields are filtered on selected paths. Arbitrary output can still contain secrets.

| Source | Evidence |
|---|---|
| `codex` | Ordered batches with prompts sent by ARC, thread and turn IDs, pod, model, usage updates before thread filtering, messages, public CLI summaries when supplied, plans, diffs, item starts and completions, errors, calls and results. Includes filtered stderr and supported diagnostic rows from the temporary Codex home. |
| `mcp` | ARC tool requests and replies observed by the controller under the active grant. A pending reply can settle later. |
| `pod` and `container` | Image and container IDs, state, restarts, exit information and available timestamped output for controller, provider, transfer, research, chat and evaluation containers since activation. |
| `debug` | Recorder lifecycle, size limit and detected gaps. |

Code-mode actions such as polling a process can be absent from normal Codex item events. Newly started debug threads request the experimental detailed stream. ARC projects only recognised tool fields from it. It discards the raw envelopes. It excludes private reasoning, authentication exchanges, inline image URLs, profile files, database dumps and login job logs. The transcript shows model activity that reached ARC. It cannot reconstruct an internal model prompt, unseen thoughts or every output fragment from a killed process.

Start a fresh thread for a complete test. A pre-existing thread may lack tool detail or process logs. There is no backfill. Short-lived containers can disappear between two-second polls. A failed log reader, revoked grant, abrupt exit, network failure or oversized event can leave gaps. The launcher buffers up to 256 queued records, 8 MiB pending and 4 MiB per batch. Diagnostic database reads are limited to 4,096 rows per pass. Inspect `INCOMPLETE`, missing turns, missing end markers, sequence gaps, dropped counts, `gap`, `log_gap`, `tool_gap` and `size_limit`. Even a complete sequence cannot establish the absence of unobserved activity.
