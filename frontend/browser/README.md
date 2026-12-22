# Browser review

From `frontend/`, install dependencies with `npm ci` and install Chromium with
`npx playwright install chromium`. Then run

```sh
npm run build
node browser/review.mjs --bench --video
```

Omit either optional flag for a shorter run. The script starts an ephemeral
loopback HTTP server for the production build, serves deterministic synthetic
controller responses, rejects writes and blocks external page requests. It
requires no controller, database, deployment or credentials. Do not point the
test at a running ARC instance.

Screenshots and `measurements.json` go to `browser/test-results/` (ignored).
The video flag adds `drift.webm`. The default review checks campaign selection,
budget exceptions, dialogs and cancellation, trial filtering and audit details,
late responses, empty graphs, stale data, viewport geometry, keyboard camera
rotation, fullscreen, paused and hidden rendering, WebGL context recovery and
the reduced-motion Canvas fallback. Review the PNGs separately for legibility
and fidelity. Run one instance at a time in each checkout.

## Interpreting the measurements

The script uses headless Chromium with ANGLE SwiftShader and reports the
renderer string. These results cannot establish hardware GPU performance.
The probe wraps browser APIs before application startup. It does not modify
the production bundle. Timings are milliseconds.

- `ingest` spans reading the topology response body through dispatch to the
  layout worker. It includes decoding, JSON parsing, adaptation and worker creation.
- `worker` is the round trip to the layout worker, including startup, message
  copies and scheduling. It is an upper bound on layout CPU time.
- `first` measures navigation start to the first WebGL composite submission
  after worker completion. This includes local HTTP, scripts and shader setup.
  Submission does not guarantee GPU completion or presentation.
- `drift` and `interaction` each sample about 1.5 seconds. Interaction sends
  one rotation key event per animation frame. FPS counts composite submissions.
  p50 and p95 describe intervals between them. An unchanged one-node graph can
  have zero drift frames, in which case interval percentiles are null.
- `longestTask` uses Chromium's long-task observer. Zero means no main-thread
  task over the reporting threshold was observed.
- Heap snapshots use Chromium's post-GC JavaScript heap. Object counts track
  WebGL create/delete calls across 20 campaign switches. These checks can
  reveal growth but cannot measure GPU bytes or establish leak freedom.

Benchmarks run separately from video recording. Repeat on the same host before
drawing performance conclusions. The mobile screenshot uses a narrow CSS
viewport, without device, touch or thermal emulation.

## Optional hardware comparison

On a Linux Vulkan test host with a hardware GPU, run the following after building.

```sh
node browser/hardware.mjs
```

This launches Playwright's Chromium headless shell with the software rasterizer
disabled and the GPU blocklist bypassed for this loopback test only. It checks
the selected backend, samples the same camera motions, records PNGs and
`hardware.json`, and destroys the WebGPU device to verify fallback. Use the
reported adapter to confirm the GPU. The WebGPU probe timestamps queue submissions
and the WebGL2 probe timestamps composite draws. Both can hit the browser's frame
rate cap. Neither measures actual presentation latency or available GPU headroom.
