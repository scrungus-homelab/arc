# 0022 — Campaign data products

**Status** Done · **Proposed** 2026-12-27 · **Completed** 2026-12-27 · **Baseline** [ARC aec550a](https://github.com/scrungus-homelab/arc/tree/aec550afa849850f212dd62e3d81af5ffd6bf8c5)

Implemented and deployed in [ARC 85c1437](https://github.com/scrungus-homelab/arc/commit/85c14379013b9b10d168a0c2e486a9633a9ad16a) through [PR #59](https://github.com/scrungus-homelab/arc/pull/59). See the [publication and query guide](https://github.com/scrungus-homelab/arc/blob/85c14379013b9b10d168a0c2e486a9633a9ad16a/docs/data-products.md).

## Shipped decisions

- Operators can publish reviewed worker tables or delegate one exact release to the Mastermind for 24 hours. Dashboard and agent reads use the same campaign permissions and version history.
- An approved offline Python producer can refresh a summary from one published worker table hourly, daily or after evaluation. Pausing research suspends scheduling. A failed run preserves the last successful version. Refreshes use no inference tokens.
- Operators can approve selected fields from immutable NDJSON snapshots on a read-only workspace volume. Reads verify the requested block, apply typed filters and bind pagination to the selected version and query. The storage owner retains the files. Provisioning individual datasets and building project-specific charts remain with the workspace owner.

Validation included a disposable PostgreSQL suite, an offline container run, authenticated dashboard and MCP reads, desktop and mobile previews and fleet rollout checks. No private dataset was published as part of the release.

## Original proposal

**Decision requested** Adopt a common contract for named, versioned campaign datasets and trial it with one existing worker output before adding scheduled production or external storage.

## Executive summary

A campaign can produce a useful table today, but a dashboard author needs to know which investigation produced it and how to obtain it. A campaign data product gives that table a stable name, a schema and a history. A dashboard can request a particular version, chart it and link each result back to its source. Agents can discover the same data without loading entire files into their context.

Research projects own calculations. ARC owns publication, access control, provenance and retrieval. Personal dashboards own presentation. Routine refreshes should eventually run project code without model calls. The principal risk is exposing private or misleading outputs. Publication must be deliberate, restricted to the campaign and independent of scientific acceptance.

## Current behaviour and problem

At the baseline revision, [worker outputs](https://github.com/scrungus-homelab/arc/blob/aec550afa849850f212dd62e3d81af5ffd6bf8c5/arc_lab/controller/mcp/artifacts.py) already have an owning campaign, attempt, investigation, digest and report. The [MCP registry](https://github.com/scrungus-homelab/arc/blob/aec550afa849850f212dd62e3d81af5ffd6bf8c5/arc_lab/controller/mcp/registry.py) supports listing a report's files and reading text excerpts. The [dashboard evidence reader](https://github.com/scrungus-homelab/arc/blob/aec550afa849850f212dd62e3d81af5ffd6bf8c5/arc_lab/controller/graph.py) exposes evaluations, implementations and citations. A handoff citation contains a reference, size and checksum. It does not expose arbitrary file contents.

Keep those boundaries. Add an explicit way to publish selected structured outputs. A dashboard should never have to scrape report prose, guess the latest filename, hold storage credentials or ask an agent to recalculate a chart on every page load.

## Worked example

All interfaces, names and values below are illustrative and unimplemented.

A synthetic compiler campaign measures build time. Project code writes a JSON table as a worker output. One row looks like this.

```json
{"target":"small","samples":40,"median_ms":184,"p95_ms":252}
```

After collection, an authorised publisher identifies the report's output by ID. It supplies metadata rather than repeating the rows in a model response.

```json
{
  "name": "build_times",
  "output_id": 482,
  "schema_version": 1,
  "expected_latest": 6,
  "columns": [
    {"name":"target","type":"string"},
    {"name":"samples","type":"integer"},
    {"name":"median_ms","type":"number","unit":"ms"},
    {"name":"p95_ms","type":"number","unit":"ms"}
  ],
  "key": ["target"]
}
```

ARC validates the rows and returns version 7. A dashboard plots the median and tail latency. Selecting a point opens the originating investigation and linked evidence. A comparison pins versions 6 and 7. If version 8 arrives while the dashboard is reading pages, the comparison stays reproducible. A browser review marker can record the last seen version per workspace, campaign and product.

## Publication and ownership

- Make the same facility available to every campaign. A campaign with no published products returns an empty catalogue. Existing private attachments remain private. No automatic backfill or campaign feature switch.
- Derive workspace, campaign and actor from authenticated server context. Resolve the output through its owning campaign and completed report. Confirm its digest and eligibility before parsing. A guessed ID, path, URL or digest grants no access.
- Start with bounded UTF-8 JSON tables and explicit column types, units, nullability and optional row keys. Reject malformed data, duplicate keys, non-finite numbers, oversized inputs and schema mismatches. Treat strings as data, never as markup or executable code.
- Give each product a stable name within its campaign. Track schema version separately from data version. Require an explicit new schema version for incompatible changes. Clients can pin the schema they understand.
- Record the source output, producer, publisher, investigation, project revision, input digests where available, observation period, publication time, row count and evidence links. Distinguish reported observation times from controller timestamps. Mark unknown provenance explicitly.
- Reuse the stored artifact and its quota accounting. Store immutable version metadata and a current pointer in PostgreSQL. Publish atomically with an expected previous version and an idempotency key. Replaying a completed operation returns its receipt. Concurrent conflicting publications require reconciliation.
- Publishing makes data readable within the authorised campaign. It never writes to GitHub, upgrades a claim, accepts a candidate, changes evaluator authority or merges research. Show experimental, disputed or superseded evidence alongside the data when applicable. The latest observation may be unvalidated.
- Exclude secrets, protected evaluator inputs, holdouts and unrestricted workspace files. Start with explicit owner approval of the source and fields. A future producer grant should bind the approved project revision, output contract and permitted inputs. An agent cannot grant itself new access.

## Proposed interfaces

Use one controller implementation behind authenticated dashboard requests and permission-scoped MCP tools. Dashboard access is read-only. The example SDK represents the currently selected campaign.

| MCP operation | Proposed dashboard equivalent | Behaviour |
| --- | --- | --- |
| `data.list` | `arc.data.list()` | Page through names, current versions, freshness and availability. |
| `data.describe` | `arc.data.describe(name)` | Return schema, units, source, evidence links and refresh status. |
| `data.read` | `arc.data.get(name, {version, columns, cursor})` | Return bounded rows and a cursor pinned to the resolved version. |
| `data.versions` | `arc.data.versions(name)` | List historical versions with timestamps and provenance. |
| `data.compare` | `arc.data.compare(name, 6, 7)` | For compatible keyed tables, page through added, removed and changed rows. Leave statistical interpretation to project code. |
| `data.publish` | No dashboard write API | Publish an eligible output under an approved grant and return a receipt. |

Recheck access on every read, including subsequent pages. Bind cursors to tenant, campaign, product, version and query. Cap response bytes and row counts. The dashboard can check the catalogue for newer versions without downloading unchanged rows. Agents retrieve metadata and selected rows on demand. No automatic prompt injection or mastermind wake-up.

Provide a basic shared dashboard view showing available products, freshness, a bounded preview and links to evidence. A personal frontend can use the same API to build specialised visualisations. Never embed private datasets in public frontend source, static build assets or browser logs.

## Delivery milestones and acceptance tests

### 1. Publish and retrieve existing outputs

Implement the catalogue, immutable versions, publication receipts, bounded retrieval and a dashboard preview. Exercise both MCP and browser reads against the same synthetic data. Add keyed comparison after version pinning works. Test cross-campaign denial even when two campaigns store identical bytes, revoked access between pages, schema evolution, retries and conflicting publishers.

### 2. Refresh without inference

Allow project-owned producers to run after an evaluation or on a schedule. An illustrative project declaration might look like this.

```yaml
products:
  build_times:
    command: ["python", "research/build_times.py"]
    output: results/build_times.json
    refresh: [after_evaluation, hourly]
```

Run the approved revision in an isolated job with explicit input grants, bounded CPU, memory, time, storage and concurrency. Never execute project code inside the controller. The declaration confers no permissions. Infrastructure supplies scoped credentials and network policy. Private connectivity from [proposal 0021](https://github.com/scrungus-homelab/arc/blob/f6de2abf81857c28d3ba5802dce7acfa76ff8afe/proposals/0021-campaign-tailnet-access.md) is a separate concern. A reachable service does not authorise reading or publishing its data.

Coalesce duplicate events, prevent overlapping jobs for the same product and avoid refresh loops. Record run receipts, cost, freshness and failures. Keep the last successful version visible with its age and failure reason. Do not charge inference tokens, start an agent turn or run a protected evaluator to refresh data. Test these invariants with a synthetic scheduled job and a failed retry. Default to suspending scheduled work on pause until independent scheduling semantics are agreed.

### 3. Read large external snapshots

Support immutable, authorised storage references with checksums and bounded server-side queries. Start with projection, typed filters and pagination. Keep raw archives in their owning storage. No arbitrary SQL, browser credentials or caller-supplied network locations. Verify that queries return only approved fields and remain pinned to the same snapshot. If a source disappears or changes unexpectedly, report that version as unavailable.

## Failure modes, migration and rollback

Apply additive schema changes once across the fleet. A publication failure leaves the previous pointer intact. Quotas include metadata and retained versions. Define retention before enabling unattended refreshes. Preserve references used by evidence and distinguish expired data from an empty result. Revoking a product immediately blocks future reads, including pinned versions. Previously downloaded bytes cannot be recalled.

For rollback, stop producer scheduling and drain in-flight publications before reverting readers. Preserve existing artifacts, receipts and version metadata. The packaged dashboard must still work without any products. No change to research acceptance, campaign budgets or existing artifact visibility is required for phase one.

## Alternatives and trade-offs

Local file import is useful for one-off exploration but loses shared provenance and automatic refresh. A separate analytics service introduces a new deployment and permissions model for every workspace. Reconsider one only if bounded project jobs and stored snapshots cannot meet a demonstrated latency or compute requirement. Domain-specific analytics and orchestration changes remain outside this proposal.

## Open decisions

1. Who may publish under a standing owner grant? Start with explicit approval for each publication, then evaluate delegation to the mastermind and named producers.
2. Which schema changes can readers accept automatically? Start with exact schema compatibility and explicit version selection.
3. What retention and compute limits should apply? Measure representative workloads before choosing defaults.
4. Should owners be able to keep scheduled refreshes running while research is paused? Define the visible controls and independent accounting before enabling that behaviour.

## First independently testable slice

Use two disposable campaigns with the same product name. Collect a small JSON worker output in each. Publish one with explicit approval, read it through the campaign-scoped MCP and dashboard paths, and verify that the other campaign cannot retrieve it. Repeat the publication and confirm a single receipt and no duplicated artifact. Publish a second version, then reject a malformed third version. Verify that the dashboard still shows version two, can reproduce version one and links to the originating report. Confirm that the original attachment permissions, evaluation status, token ledger and agent queue are unchanged. This slice needs no external storage, scheduled job, live inference or personal dashboard deployment.
