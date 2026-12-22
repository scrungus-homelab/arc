# Exploration topology graphics

ARC uses a custom TypeScript renderer with a default two-draw WebGL2 path and an optional WebGPU compute path. The renderer has no third-party runtime dependencies. The only input is the selected campaign's layout. It has no network access or knowledge of inference, acceptance or evaluator policy.

## Alternatives reviewed

| Project | Evidence and trade-off |
| --- | --- |
| [Three.js AsciiEffect](https://github.com/mrdoob/three.js/blob/dev/examples/jsm/effects/AsciiEffect.js) (MIT) | The example draws into a canvas, reads image data and generates table content. Even with GPU scene drawing, conversion and text updates cost CPU time each frame. Colour support is useful but adds more markup. |
| [pmndrs postprocessing](https://github.com/pmndrs/postprocessing/blob/main/src/effects/glsl/ascii.frag) (Zlib) | Genuine GPU conversion with an atlas and optional uniform colour. Its centre sample and luminance ramp work well for broad opaque surfaces. Thin edges may miss the centre. Semantic markers, depth and orientation would need a custom pass, plus the Three.js stack. |
| [3d-force-graph](https://github.com/vasturiano/3d-force-graph) (MIT) | Mature interactive Three.js scene, custom links and incremental graph data. A simulation and scene graph would duplicate our layout worker and camera ownership. ASCII still needs a separate effect. |
| [OGL](https://github.com/oframe/ogl#size) ([Unlicense](https://github.com/oframe/ogl/blob/master/package.json)) | Small shader-friendly wrapper with a documented core around 8 kB compressed. Can handle both passes, but the custom coverage logic, restoration and update scheduling remain ours. |

The review used the upstream source branches and available documentation. These are architectural comparisons, with no third-party frame-time measurements or assumptions about future maintenance. The two-pass implementation avoids tracking engine and plugin compatibility. ARC must maintain its shaders, control bindings and context recovery directly.

## Projection and cell selection

The camera rotates in 3D with orthographic projection. Perspective would make the front markers cover more distant paths during drift. Projected bounds follow the nodes with damping during drift and an immediate fit for large discontinuities. Explicit zoom can take parts of the layout out of view.

Each real link contributes a tapered curve between its actual endpoints. Below 150 edges each curve has 24 segments. Four helical filaments wind around the main shaft in a local orthonormal frame. Their radius falls to zero at each endpoint. Tests, supporting evidence and contradictions use a single fine strand. A rounded surface normal controls lighting and glyph density. At 150, 750 and 2,500 edges detail drops to one strand with six, two and one segments respectively. The last level draws straight segments. Every resolved edge remains in the buffer. Coincident edges, self-links and overlapping markers may share a cell. This overview does not identify all relation types or distinguish every edge direction.

On the default WebGL2 path, the renderer uses two passes.

1. A reusable instance buffer carries two 3D endpoints, radius and marker class. One instanced draw projects conservative bounding quads onto a cell-resolution framebuffer. Distance to the projected segment gives fractional coverage even when a thin line misses the cell centre. A depth attachment resolves overlaps by depth, coverage and marker priority.
2. Each winning cell holds a glyph index, intensity and activity flag. A full-screen triangle samples a monochrome atlas rasterised at the current physical cell dimensions. No per-frame pixel readback, DOM text creation or canvas upload is needed.

Orange `@` means active, `#` marks a hub with at least four incident endpoints and `o` marks other nodes. Activity takes precedence. Dots, colons and directional strokes delineate paths. The surrounding marks add volume to the same geometry. Neither brightness nor drift indicates scientific confidence.

## Optional WebGPU path

Append `?renderer=webgpu` to the dashboard URL or add `&renderer=webgpu` to a campaign bookmark. The footer reports the actual backend. Rendering uses the viewing device. Opening the homelab dashboard from another computer does not allocate the server GPU.

The optional module shares the same geometry, camera, spacing and atlas. One WGSL compute invocation projects each segment and clips its footprint to the grid. An atomic maximum resolves conflicts using a packed value with visibility priority in the upper 16 bits and brightness, activity and character in the lower 16. A second pass composites a full-screen triangle. The frame stays on the GPU.

WebGPU needs a [secure context and available adapter](https://developer.mozilla.org/en-US/docs/Web/API/GPU/requestAdapter). The dashboard checks for a hardware adapter and builds both pipelines before acquiring the canvas. Initialization failures fall back to WebGL2. After device loss the canvas type is fixed, so a Canvas 2D overlay keeps the scene usable. Reload to retry hardware rendering.

The two implementations make different tradeoffs. WebGL2 uses the rasterizer to cover cells in parallel. WebGPU can directly combine cell data in storage buffers, but overlapping writes contend and long segments involve more work per invocation. Both reached the frame cap in the hardware comparison. One full Chromium headless launch configuration produced a black WebGPU capture despite a populated GPU texture. Chromium headless shell rendered correctly on the same adapter. Given this compatibility difference and the measured parity, WebGPU remains opt-in.

## Integration and limits

Call `createRenderer(canvas)` once with a CSS-sized canvas in a positioned container. Pass immutable snapshots to `update(layout)`. Pass an empty layout on campaign changes. `pause(true)` disables automatic motion while allowing direct manipulation. Drag or use left and right arrows to rotate. Shift-wheel or plus and minus zoom. Home, zero or double-click resets the camera. The host owns fullscreen and reduced-motion preferences.

Drift targets 20–25 frames per second on WebGL2 and about 10 on Canvas. Input requests the next animation frame. Hidden and offscreen surfaces suspend, and stationary paused scenes do no further work until invalidated. Device pixel ratio is capped at two with a five-megapixel surface budget. Unchanged layouts skip geometry generation and upload.

The live `mode` getter reports `loading`, `webgl2`, `webgpu`, `canvas` or `unavailable`. Canvas draws a simpler projected grid. A temporary sibling surface handles WebGL loss since the original canvas cannot switch context type. Restoration recreates GPU resources from retained geometry. Call `dispose()` on unmount to release observers, timers, listeners and GPU resources.

## Focused checks

Run `npm test -- src/graphics/geometry.test.ts` from frontend for marker priority, endpoint preservation across detail levels, update detection and camera framing.

See the [visual comparison and hardware measurements](instrument/README.md) and [browser test procedure](../frontend/browser/README.md).
