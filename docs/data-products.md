# Release a worker table to a campaign

Use the controller environment for the intended workspace, with its usual PostgreSQL connection, stack identity and migrated schema. Only a trusted operator runs the publication command. Obtain campaign owner approval before exposing a table. Keep the review, manifest and receipts private. Never give an agent or dashboard database credentials.

## Review the source

Use the campaign's worker report and `artifacts.list` to identify the output ID. Choose a completed report from an uncancelled worker operation. The output must already be a UTF-8 JSON array of flat objects. A filename or a content hash alone grants no authority.

Here is an example private manifest for output 482 in a synthetic build experiment. Replace it with the actual ID and schema. Set `expected_latest` to zero for a new name or the last released data version for an update.

```json
{
  "name": "build_times",
  "output_id": 482,
  "expected_latest": 0,
  "schema_version": 1,
  "columns": [
    {"name": "target", "type": "string"},
    {"name": "elapsed", "type": "number", "unit": "ms"}
  ],
  "key": ["target"]
}
```

Names start with an ASCII letter, followed by letters, digits or underscores, up to 48 characters. Columns support string, boolean, integer and number. Mark optional values with `"nullable": true`. Every row must include every column. A key is optional. For comparisons, declare unique, non-null key fields. Changing the key, column order, type or units requires an increased schema version.

The initial limits are 1 MiB per file, 10,000 rows, 32 columns and 8 KiB per encoded row. Use project code to prepare bounded summaries. The command does not fetch external datasets.

## Approve one version

Run the first command in a private terminal. Inspect the entire output including all rows, the producer, project revision, source report and digest. Do not approve secrets, private paths, holdouts or data outside the approved scope. ARC validates the structure and provenance. A human must check whether the contents may be shared.

```sh
python3 -m arc_lab.controller.products demo table.json
python3 -m arc_lab.controller.products demo table.json --confirm REVIEW_DIGEST
```

Replace `REVIEW_DIGEST` with the review value from the first command after approval. A retry with identical inputs returns the same receipt. If the expected version changed, review the new publication before preparing another update. The receipt records the operator role. Keep the individual operator identity with the approval record.

Check **Research → Data products** for the new version and source report. A publication does not alter research acceptance, start work or grant access to other files.

## Read and withdraw

The dashboard helper `dataProducts(campaign)` in `frontend/src/products.js` uses the current authenticated session. Agents have the equivalent read-only MCP calls. Treat all returned strings as untrusted data.

| Tool | Arguments |
| --- | --- |
| `data.list` | Optional `after` from the previous catalogue page |
| `data.describe` | `name`, optional `version` |
| `data.versions` | `name`, optional `before` |
| `data.read` | `name`, optional `version`, `columns`, `filters` and `cursor` |
| `data.compare` | `name`, `from_version`, `version` and optional `cursor` |

Keep the returned version and column selection fixed when using a row cursor. Comparisons return changed, added and removed rows as before/after pairs. Browsers can request the same operations with GET `/research?campaign=demo&tool=data.read&name=build_times&version=1&columns=target,elapsed`.

To withdraw **all versions** of the named product, supply the latest receipt. This permanently retires that product name in the campaign. It does not erase the original evidence or copies already downloaded.

```sh
python3 -m arc_lab.controller.products demo table.json --revoke LATEST_RECEIPT
```

## Delegate one release

Instead of publishing immediately, an operator can delegate exactly the reviewed table to the campaign Mastermind. Use the same review digest and manifest as above.

```sh
python3 -m arc_lab.controller.products demo table.json --delegate REVIEW_DIGEST
python3 -m arc_lab.controller.products demo table.json --withdraw REVIEW_DIGEST
```

The second command cancels an unused delegation. A delegation expires after 24 hours. A newer delegation for that name replaces it. Only the Mastermind has `data.pending` and `data.publish`. Pass the pending `review` and a unique `request_id` to publish. Reuse the request ID for a retry during the same turn. ARC rechecks the reviewed bytes, campaign, schema and previous version. A delegation neither wakes an agent nor allows it to choose other files. A successful publication consumes the grant and records the publishing operation.

## Schedule an offline transform

A campaign owner may approve a project producer for repeated use. Put one Python file in the reviewed package revision under `.arc/products/NAME.py`. The first implementation reads the latest released version of one worker table with the reviewed schema version. It cannot chain derived tables or access arbitrary source files. The controller checks the repository and package again before each run.

For example, `.arc/products/mean_time.py` could contain the following code.

```python
import json
from pathlib import Path
from statistics import mean

samples = json.loads(Path("input.json").read_text())
print(json.dumps([{"mean_ms": mean(row["elapsed"] for row in samples)}] if samples else []))
```

Use a separate producer manifest such as `mean.json`.

```json
{
  "name": "mean_time",
  "input": "build_times",
  "refresh": "after_evaluation",
  "schema_version": 1,
  "columns": [{"name": "mean_ms", "type": "number", "unit": "ms"}]
}
```

Run the first command and review the script, input, schedule and destination. Approval covers future outputs of this script for the same input name and schema version. Use the digest only after the owner has authorised that scope.

```sh
python3 -m arc_lab.controller.product_jobs demo mean.json
python3 -m arc_lab.controller.product_jobs demo mean.json --confirm REVIEW_DIGEST
```

Use `--disable GRANT_DIGEST` instead of `--confirm` to stop future runs and block in-flight publication. Changing the script or package requires fresh approval. The script runs in the deployed base subscription image, offline with no campaign credentials, one CPU, 512 MiB of memory, temporary storage and a 20-second execution deadline. Use deterministic code. ARC does not prove that the script is deterministic.

The scheduler serialises refreshes per controller. Hourly and daily schedules start when eligible. The `after_evaluation` schedule starts on the next evaluation, coalescing events between runs. A paused campaign suspends scheduling. Refreshes consume compute and storage but no inference tokens. Update the host peer executor alongside the controller. An older executor cannot run these packets.

Use `data.status` with the output name for schedule and most recent run details. Failed runs preserve the last successful publication. Interrupted runs expire after two minutes. ARC waits for the next trigger. Unchanged results for the same input and grant reuse their version. Derived output storage is capped at 256 MiB per campaign. Revoking the input withdraws dependent versions. Disabling a schedule preserves published results.

## Release a mounted snapshot

Use a dedicated, workspace-scoped volume of immutable exports. Set the stack's `snapshotClaim` to an existing claim in the controller namespace. The controller mounts it read-only at `/var/run/arc-snapshots`. Only the trusted exporter should have write access. Keep protected data off this volume. Use storage with bounded I/O timeouts and stable file modification times. No external storage is needed for ordinary tables.

Export a regular UTF-8 NDJSON file, one object per line. Use at most 8 KiB per line including the newline, 1 GiB per file and 16,384 blocks per version. ARC starts a new block after 4,096 rows or 512 KiB. Compute SHA-256 over the exact bytes. The filename is the lowercase SHA-256 of the UTF-8 campaign name, a hyphen, the lowercase file checksum and `.ndjson`. For example, on the trusted exporting system with the destination mounted as `$EXPORTS`:

```sh
printf '%s\n' '{"target":"small","elapsed":14}' '{"target":"large","elapsed":70}' > timings.ndjson
prefix=$(printf %s demo | sha256sum | cut -d' ' -f1)
sha=$(sha256sum timings.ndjson | cut -d' ' -f1)
cp -n timings.ndjson "$EXPORTS/$prefix-$sha.ndjson"
cat > snapshot.json <<JSON
{"name":"timings","snapshot":"$sha","expected_latest":0,"schema_version":1,
 "columns":[{"name":"target","type":"string"},{"name":"elapsed","type":"integer","unit":"ms"}]}
JSON
```

Review the export and the allowed columns with the owner. Run the same two `products` commands as above using `snapshot.json` on the controller. The review prints metadata and the checksum. Inspect the data at the source before confirming. Each command scans the export. ARC stores a block index and verifies the selected block on every page. Only declared fields can be read or filtered. Retain every released file unchanged for the lifetime of its references. Publish changes under a new digest and increment `expected_latest`. If a file goes missing or fails verification, restore the original file including its timestamp or publish a new version. Use the standard revocation command to retire a name. Snapshot tables cannot be used as scheduled inputs or compared by key.

## Query selected rows

The dashboard SDK sends filters in a JSON body to `POST /research` using the authenticated session. This operation only reads data. For example:

```js
const tables = dataProducts(campaign)
const query = { columns: ['target'], filters: [{column: 'elapsed', op: 'ge', value: 50}] }
let page = await tables.get('timings', query)
for (;;) {
  renderRows(page.rows)
  if (!page.next_cursor) break
  page = await tables.get('timings', {...query, version: page.version, cursor: page.next_cursor})
}
```

MCP `data.read` accepts the same options. Supply up to eight conditions. All must match. Use `eq` or `ne` with a typed literal, or `lt`, `le`, `gt`, `ge` with numbers. Null fields never match. Each page inspects at most one snapshot block and returns up to 50 rows within the byte limit. A page can be empty with a continuation cursor. Keep the version, projection and filters fixed. Stop when the cursor is null.
