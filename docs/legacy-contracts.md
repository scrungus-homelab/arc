# Legacy agent contracts

This audit covers the Python paths under `arc_lab` outside the controller.
Local commands, registered project jobs and fixtures still call these adapters.
See [campaign upgrades](campaign-standard.md) for the subscription controller. Changing their
prompts alone cannot grant a safe native workspace.

## Changes to shared code

* `source_edits.packet` and `apply` no longer impose eight edits per reply.
  The registered-source format supports any nonempty sequence of disjoint
  unique anchors that fits the transport. The inference adapter checks the
  16 KiB wire message. A count derived from the minimum encoded edit size
  rejects impossible arrays early in direct calls. The 32 KiB resulting
  source bound, path match, base digest at admission, ambiguity diagnostics,
  and rejection of overlaps and no-ops remain. `patch_executor` embeds this
  same codec and compares the returned artifact with the host result.
* `Research.offer(delegate=True)` can offer a whole conflict set when every
  path is approved and present on both sides. The trusted delegate calls
  `Research.act(view, "upstream:adapt", rationale, replacement=files)` with
  a mapping from exact paths to complete file bytes. A legacy pair still
  resolves one file. The mapping supplies the entire resolution, so the
  prediction is ignored on this path. No clean file can ride along.
  The controller refreshes both tips under lock, recomputes the conflicts
  and checks scope again. It rejects missing or extra paths, project
  metadata, binary NULs, conflict markers and more than 256 KiB in total.
  It grades one combined candidate and journals the outcome before any
  research publication. Production integration remains separate.

## Remaining boundaries and migration

| Path | Existing behaviour and outstanding work |
| --- | --- |
| `bounded_loop.run` | Serial menu, previous choices filtered, four JSON strings limited to 3,500 characters each, no tools, optional evidence review and a terminal interpretation turn. The loop reserves usage before dispatch. A native director needs independent durable operations, retrieval and receipts before replacing this loop. |
| `inference.validate`, `local_codex`, `codex_inference` | Version 1 checks role, workspace, output contract, no requested tools and a 350 second ceiling. Local inference requires explicit no-tools support. Route native sessions through a separately approved isolated backend. Do not enable tools in the host adapter. |
| `snapshot_run`, `snapshot_artifact`, `rust_snapshot`, `worker_result` | The registered snapshot still admits one approved output path and a no-patch reason of up to 4 KiB. That reason is agent testimony. It does not establish experimental evidence. A multi-file collector needs a reviewed manifest, independent validation and artifact retention. |
| `accepted_tip`, `research` | The existing tip store takes multiple admitted existing files and requires a candidate for grading. Keep knowledge-only reports outside that publication path. The manual upstream adaptation format still supports one anchor or side selection per path. The new delegation API needs a caller capable of obtaining all approved conflict files in one metered operation. Single-file snapshot workers cannot do this automatically. |

Existing runner schemas, registered environments, project packages and
campaign approvals were left unchanged. Review any pinned adapter revision
before rollout. No live deployment is implied by these tests.

## Regression checks

`tests/test_source_edits.py` compares 24 disjoint changes on the host and
in the isolated Python command embedded in the worker spec. It exercises
missing and overlapping anchors, empty and impossible arrays, and scope
escape. `tests/test_research.py` uses temporary Git remotes and an injected
grade to exercise multi-file conflicts, deletion review, scope and size
rejections, failed evidence, and publication of a passing combined tree.
These tests exercise Git behaviour without running a product evaluator.
