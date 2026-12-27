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
| `data.read` | `name`, optional `version`, `columns` and `cursor` |
| `data.compare` | `name`, `from_version`, `version` and optional `cursor` |

Keep the returned version and column selection fixed when using a row cursor. Comparisons return changed, added and removed rows as before/after pairs. Browsers can request the same operations with GET `/research?campaign=demo&tool=data.read&name=build_times&version=1&columns=target,elapsed`.

To withdraw **all versions** of the named product, supply the latest receipt. This permanently retires that product name in the campaign. It does not erase the original evidence or copies already downloaded.

```sh
python3 -m arc_lab.controller.products demo table.json --revoke LATEST_RECEIPT
```
