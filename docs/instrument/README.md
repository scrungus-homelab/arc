# Instrument Split

The Kubernetes controller serves a campaign workspace at its existing private root URL. The separate local SQLite dashboard launched by `./arc dashboard` is unchanged.

![Dashboard with five synthetic campaigns and nine trials](1920.png)

[1440 × 900](1440.png) · [1280 × 800](1280.png) · [390 × 844, full page](390.png) · [Camera drift recording](drift.webm)

## Operator guide

Select a campaign on the left to inspect its budget, blockers and actions. Copy the address to bookmark it. The controller reports both desired and actual state. A completed campaign can still show an overage. The list measures consumption against the smaller of its budget and its effective ceiling. The inspector shows the authored budget alongside the cap. Unknown receipts and historical waivers remain visible.

Expand the inspector sections for Git comparisons, benchmark evidence and resource details. Choose **Research** for the full record browser, provenance, human input and investigation controls. Use **Trials ledger** for receipts and **Operator history** for change records. The trial filter applies to the current page. Expand a digest to copy it. Hover or focus telemetry for details. On narrow screens the panels stack and the ledger scrolls horizontally.

The topology shows the selected campaign. Orange marks an active frontier item. Drift is camera motion only. Drag or press the left and right arrows to rotate, Shift-scroll or press plus and minus to zoom, and double-click or press Home to reset. Pause Drift leaves the camera responsive. Reduced motion starts paused. Escape exits fullscreen.

## Architecture and boundaries

- Svelte 5 and strict TypeScript own the overview. The original research reader and form workflows remain in a scoped JavaScript module, exercised through browser tests. Vite bundles local IBM Plex Mono and Inter, CSS, JavaScript and a dedicated layout worker.
- The existing Python handler serves the index and same-origin assets. The index revalidates and hashed assets can be cached privately. The controller and synthetic images use a digest-pinned Node 22 build stage with `npm ci`. Only static build output enters the Python runtime. No new service, database migration, secret, ingress or manifest is required.
- The overview polls `/api` every five seconds. Its cursor stacks are independent. Stale responses are discarded. An outage leaves the previous view visible, marks it stale and disables campaign controls. The controller remains responsible for eligibility, approvals, request deduplication, policy and accounting.
- A private read-only `GET /topology?campaign=NAME` reads a repeatable PostgreSQL snapshot. Version 1 includes node IDs, kinds, statuses, frontier activity and typed directed edges. It excludes record bodies. The response flags truncation above the newest 10,000 nodes or 40,000 links between them. Counts describe the returned slice. Research retains access to the underlying records.
- The selected campaign polls topology every ten seconds with a private ETag. Unchanged snapshots skip layout. Revalidation still incurs query and serialization costs. Hidden tabs suspend polling. A campaign change aborts reads, clears the old graph and terminates the worker. Sequence numbers guard late results.
- The worker orders a spanning forest for placement only. It preserves old positions on growth and returns every original relation, including cycles, shared descendants and cross-links. The default WebGL2 renderer projects the geometry into glyph cells and samples a cached glyph atlas. Canvas is the fallback. See the [renderer design and upstream comparison](../graphics-engine.md).

## Parity checks

| Area | Retained behaviour and validation |
| --- | --- |
| Campaign controls | Creation, configuration, resources, approvals, resume, pause, budget and permanent stop. Browser tests intercept requests, check reasons, revisions, request IDs, confirmation, cancellation and retry. |
| Research | Search, record and evidence inspection, history, measurements, frontier paging, guidance, hypotheses, queue, priority, pause and resume. Browser tests exercise keyboard navigation, rejected requests and late reads. |
| Operational status | Fleet telemetry, synthetic units, controller readiness, subscription observations and recovery. Tests intercept refresh and verify the observed session and control header. |
| Accounting and trials | Overages, missing and zero limits, waivers, receipt links, visible campaign filters and independent trial and audit cursors. Unit and browser checks use controlled inputs. |
| Inspector | Imported counts, policy warnings, repository key status, Git comparisons, proposals, benchmark receipts, GPU jobs and evaluator limits. Reviewed against the previous controls. External destinations and live credentials were not exercised. |
| Access and persistence | Private host and peer checks, same-origin CSP, existing write routes and validation. PostgreSQL tests cover empty, active, cross-campaign and truncated snapshots plus cache revalidation. |

## Reproduce locally

Use Node 22.22 or compatible and run from the repository root.

```sh
cd frontend
npm ci
npm run demo
```

Open the printed loopback URL. The synthetic preview rejects writes and provides the overview and topology only. Stop it with Ctrl+C. For controller integration run `npm run build` before starting a disposable controller from source. The Python handler looks for the packaged bundle first, then `frontend/dist`.

```sh
npm run check
npm run lint
npm test
npm run build
npx playwright install chromium
npm run test:browser
node browser/review.mjs --video --bench
```

See [browser methodology](../../frontend/browser/README.md) and the [controller validation guide](../controller-validation.md). Run database tests only against disposable PostgreSQL.

## Review evidence

The reference at 1920 × 1080 has a 56 px header, 60 px telemetry strip, 24/36/40 split and 32 px ledger rows. The built fixture reproduced those boundaries within a pixel and displayed five campaigns and nine trials. At shorter desktop heights the list and inspector scroll independently. No viewport had horizontal page overflow. The approved mock's host, performance deltas and unavailable artifact actions are omitted. The graph uses actual topology and fills more of the panel than the static sketch.

[Paused](paused.png) · [Rotated](rotated.png) · [Fullscreen](fullscreen.png) · [100 nodes](branching.png) · [Incremental growth](growth.png) · [Dense links](dense.png) · [Completed components](completed.png) · [Canvas](fallback.png)

Visual passes corrected missing button glyphs, adjusted component spacing to reveal disconnected clusters and verified mobile scrolling. The video uses the CSS fullscreen fallback to keep the recording inside the capture area. Browser tests also exercise native fullscreen.

### Hardware comparison

The second visual pass changes the fork layout, winds four filaments around each structural shaft on small graphs and uses rounded lighting and a finer character grid. All filaments join their original endpoints. The geometry and camera are shared across backends.

[38 nodes on WebGL2](webgl2-38.png) · [38 nodes on WebGPU](webgpu-38.png) · [100 nodes on WebGL2](webgl2-100.png) · [100 nodes on WebGPU](webgpu-100.png)

The Linux hardware run used Playwright Chromium headless shell 161 on an NVIDIA RTX 4070 with Vulkan. The same 1920 × 1080 page and camera input yielded the following submission rates. Both paths reached the browser frame cap. This test cannot distinguish their maximum throughput. See the [hardware samples](hardware.json) for p95 intervals and adapter details.

| Scene | WebGL2 input FPS | WebGPU input FPS |
| --- | ---: | ---: |
| 38 branching | 60 | 60 |
| 100 branching | 59.3 | 60 |
| 1,000 dense | 60 | 60 |
| 10,000 components | 60 | 60 |

Use `?renderer=webgpu` to opt into the WGSL compute path. The graph footer shows the backend in use. The browser suite checks initialization fallback and device loss. WebGL2 stays the default because a separate full Chromium headless configuration showed a black WebGPU surface on this machine. Actual user browser performance and other driver combinations remain unverified.

### Software measurements

One isolated run used Linux on a Ryzen 9 7950X with headless Chromium 161 and ANGLE SwiftShader. These are software-rendered composite submissions. First frame includes navigation, worker startup and shader initialization. Worker time includes message copies and scheduling. See [raw measurements](measurements.json) for ingestion, interval percentiles, heap and WebGL object counts.

| Nodes and shape | Worker ms | First frame ms | Drift FPS | Input FPS | Input p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 singleton | 7 | 337 | 0 | 59.3 | 16.8 |
| 38 branching | 13.9 | 58.5 | 22.4 | 21.2 | 52.3 |
| 100 branching | 16.7 | 47.7 | 7.8 | 11 | 132.1 |
| 1,000 dense | 17.5 | 811.9 | 21.6 | 20 | 55.4 |
| 1,000 lineage | 13.9 | 1234.7 | 29.7 | 36.7 | 33.1 |
| 1,000 wide | 12.5 | 270.8 | 29.7 | 35.8 | 33.5 |
| 10,000 components | 41.9 | 404.6 | 4.4 | 8.5 | 211 |

The singleton stays still by design. WebGL object counts held steady across 20 switches. Post-GC JS heap grew from 3.58 to 3.87 MB. Large graphs fall short of the interaction target on SwiftShader and many nodes can share a glyph cell. Use zoom and Research for individual records. Long-duration memory behaviour, other browser engines, real mobile devices and production traffic remain unverified.

### Build and validation

- 228 Python tests passed with disposable PostgreSQL 16. All 20 Vitest tests, Svelte checks, formatting checks, both Playwright operator suites and the visual and performance run passed.
- The production build totaled 296,126 bytes including font files and licenses. The main script measured 111.99 kB (43.71 kB gzip), the optional WebGPU module 6.24 kB (2.87 kB gzip), CSS 21.03 kB (5.33 kB gzip) and the layout worker 3.26 kB.
- Both local Podman images served the index and 14 assets as UID 65532 with a read-only filesystem, loopback networking and no Node runtime. The smoke check used the actual HTTP handler. It did not exercise cluster TLS or the live reverse proxy.
- Deployment remains a separate release decision. No campaign, allowance, subscription, live Kubernetes resource or GitOps pin was changed.
