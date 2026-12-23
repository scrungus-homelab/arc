# 0005 — UI overhaul

**Status** Done · **Recorded** 2026-12-23

[PR #40](https://github.com/scrungus/arc/pull/40) implemented the Instrument Split dashboard and live 3D ASCII research graph.

## Original brief

Implement a comprehensive, production-quality visual overhaul
of the ARC (Autonomous Research Centre) research controller
dashboard.

I have provided a Google Stitch design export and a reference
screenshot of the final approved design.

The approved design is the refined version of Direction 1:
Instrument Split.

This is an implementation task. Work autonomously through
discovery, architecture, implementation, integration, testing,
performance measurement and visual refinement.

Do not stop after producing a plan or initial prototype.

The final result should be a genuinely beautiful, extremely
performant research workstation integrated into the existing
ARC application.

The most significant new component is a real-time procedural
3D ASCII visualisation of the actual research exploration graph.

============================================================
1. OBJECTIVES AND PRIORITIES
============================================================

In descending order of importance:

1. Preserve the correctness and functionality of ARC.
2. Faithfully implement the approved visual design.
3. Produce exceptional interactive and rendering performance.
4. Implement a visually outstanding procedural ASCII renderer.
5. Maintain a clean, modular and understandable architecture.
6. Minimise unnecessary dependencies and operational complexity.

The existing ARC implementation is the functional specification.

The supplied Stitch design is the visual specification.

The ASCII artwork contained in the Stitch design is only a
placeholder. The actual renderer should be considerably more
sophisticated.

Where these specifications conflict, preserve real application
behaviour and adapt the design intelligently.

Do not take this opportunity to redesign the research system
itself.

Do not introduce speculative product features.

============================================================
2. REPOSITORY DISCOVERY
============================================================

Begin by inspecting the repository, its instructions, relevant
documentation and existing architecture.

Pay particular attention to:

- The live Kubernetes research controller
- The existing dashboard implementation
- The research director architecture
- The ARTEX-inspired exploration model
- PostgreSQL research graph persistence
- Graph nodes, typed links and provenance
- Campaign lifecycle and approval semantics
- Existing API endpoints
- Authentication and authorisation
- Current refresh and synchronisation behaviour
- Existing dashboard forms and mutations
- Evidence and artefact handling
- Token accounting
- Container build and deployment configuration
- Existing tests and CI

Distinguish the live controller dashboard from any legacy
local CLI or SQLite dashboard.

Target the dashboard that is actually used to operate the
research campaigns on the homelab Kubernetes cluster.

Inspect the existing implementation thoroughly enough to build
a functional parity checklist.

Identify every operation currently available to the user,
including operations hidden inside disclosures, forms, secondary
views and campaign-specific controls.

Inspect the supplied Stitch export and identify:

- The final approved screen
- Its source HTML and CSS
- Reference screenshots
- Typography
- Colours
- Iconography
- Layout dimensions
- Spacing
- Responsive behaviour
- Any generated placeholder functionality

Provide a short summary of the intended architecture and
significant findings, then proceed with implementation without
waiting for routine approval.

============================================================
3. FRONTEND ARCHITECTURE
============================================================

Preferred technology stack:

- Svelte 5
- Strict TypeScript
- Vite
- Native CSS
- CSS custom properties
- WebGL2
- GLSL ES 3.00
- Web Workers where appropriate

Use Svelte as a lightweight compiled frontend framework.

Avoid:

- React
- Angular
- Next.js
- Unnecessary SvelteKit infrastructure
- Heavyweight component libraries
- Generic dashboard templates
- Unnecessary state management frameworks
- Large runtime dependencies for trivial functionality
- An additional production Node.js application server

Prefer a static frontend production build served through the
existing ARC backend.

Integrate the asset build into the existing build process,
using a multistage container build if appropriate.

Node.js may be used for development and asset compilation.

It should not be required in the production runtime unless
there is a compelling technical reason.

Preserve existing API conventions and deployment mechanisms.

Do not introduce another microservice purely to serve the
frontend.

Use the repository's existing package manager conventions
where applicable and commit reproducible dependency lockfiles.

Keep the implementation modular without creating unnecessary
abstraction layers.

An illustrative frontend structure might be:

frontend/
  src/
    App.svelte
    components/
      ControllerHeader.svelte
      TelemetryStrip.svelte
      CampaignList.svelte
      CampaignItem.svelte
      BudgetIndicator.svelte
      CampaignInspector.svelte
      CampaignActions.svelte
      ResearchTopology.svelte
      TrialsLedger.svelte
    api/
    state/
    styles/
      tokens.css
      global.css
    graphics/
      graph/
      layout/
      rendering/
      shaders/
    tests/

Adapt this to the repository as appropriate.

Keep domain logic separate from presentation.

Keep rendering logic independent of Svelte.

Use explicit types for API responses, graph records and
operational states.

Avoid duplicating backend business logic in the frontend.

============================================================
4. STITCH DESIGN IMPLEMENTATION
============================================================

Reproduce the supplied design as faithfully as possible.

This is a real visual specification. Do not loosely reinterpret
it as inspiration for a generic dark dashboard.

The final implementation should be immediately recognisable
as the supplied screenshot.

Use the screenshot as the primary source of visual truth.

Use the exported HTML and CSS to recover exact values for:

- Font families
- Font sizes
- Font weights
- Letter spacing
- Colours
- Borders
- Dimensions
- Padding
- Alignment
- Layout proportions
- Icon sizing
- Surface hierarchy

Rebuild the design using maintainable Svelte components.

Do not simply embed the generated HTML.

Do not ship screenshots as interface elements.

Do not import the entire generated application architecture.

Remove generated demonstration logic, invented metrics,
placeholder campaigns and unnecessary dependencies.

Translate styling into a coherent set of reusable design tokens.

Self-host fonts and graphical assets where licensing permits.

The dashboard should work without third-party CDNs or
external font services.

Preserve the visual identity:

- Computational brutalism
- Industrial precision
- Restrained cyberpunk influence
- Near-black graphite surfaces
- Warm white typography
- Muted technical metadata
- Safety orange accents
- Muted green operational indicators
- Amber warnings
- Restrained red errors
- Square status markers
- Thin structural dividers
- Segmented budget bars
- Technical monospaced labels
- Minimal corner rounding
- High information density

Avoid:

- Purple gradients
- Glassmorphism
- Generic SaaS cards
- Decorative illustrations
- Excessive shadows
- Unnecessary rounded corners
- Gratuitous animation
- Fake telemetry
- Additional branding embellishments

The supplied screenshot includes an outer presentation
background and rounded outer frame.

Determine which elements belong to the actual application
versus the Stitch presentation canvas.

The application itself should occupy the browser viewport
cleanly without unnecessary external margins.

============================================================
5. APPROVED DESKTOP LAYOUT
============================================================

Implement the exact overall structure of the final reference.

The primary desktop interface consists of:

1. Global header
2. Horizontal telemetry strip
3. Three-column campaign workspace
4. Full-width trials ledger

Target the following approximate dimensions at 1920x1080:

- Global header: 56px
- Telemetry strip: 60px
- Main workspace: approximately 600px
- Trials ledger: remaining viewport height

Main workspace horizontal proportions:

- Campaign navigation: 24%
- Exploration topology: 36%
- Campaign inspector: 40%

Use the actual reference screenshot and exported source to
fine-tune these values.

Use CSS Grid or an equally appropriate layout mechanism.

The layout should adapt to the available viewport using
sensible minimum dimensions and flexible sizing.

Avoid unnecessary whole-page scrolling on desktop.

Use independent scrolling inside panels where appropriate.

Preserve usability at:

- 2560x1440
- 1920x1080
- 1728x1117
- 1512x982
- 1440x900
- 1280x800

Ensure the dashboard remains usable on narrower displays
and mobile devices without attempting to squeeze the entire
desktop layout into a tiny viewport.

Use responsive stacking, progressive disclosure or appropriate
panel selection on small screens.

Do not sacrifice the desktop design for mobile-first styling.

============================================================
6. GLOBAL HEADER AND TELEMETRY
============================================================

Reproduce the compact global header from the reference.

Include the existing ARC identity, controller information,
release identifier, controller readiness and New Campaign action.

Reproduce the horizontal telemetry strip using the real
operational information provided by ARC.

Include existing equivalents of:

- Database read
- Agent turns
- Reserved trials
- Unresolved trials
- Runtime configuration
- Approvals
- Last metered turn
- Latest observation

Preserve the reference's compact labelled instrumentation
appearance.

Use tabular numerals and consistent alignment.

Do not expose fictional hostnames, GPU counts, performance
improvements or approval policies taken from Stitch's mock data.

If a metric is unavailable, use an honest unavailable state
or adapt the presentation to real information already provided
by ARC.

Do not conflate missing data with zero.

Make stale or failed refreshes identifiable.

============================================================
7. CAMPAIGN NAVIGATION
============================================================

Reproduce the left-hand campaign list.

Each campaign entry should provide the appropriate existing
information:

- Campaign name
- Coloured square status marker
- Execution status
- Repository
- Revision
- Short objective
- Token consumption
- Allowance
- Segmented budget indicator

Use the selected campaign's orange left-edge indicator and
subtle background change from the approved design.

Maintain compact vertical spacing.

Approximately five representative campaigns should fit in
the upper workspace at desktop resolution.

Handle larger campaign counts with independent scrolling.

Selecting a campaign should update the inspector and research
visualisation together.

Preserve selection across refreshes.

Where practical, preserve campaign selection through the URL
so individual campaigns can be bookmarked and navigated using
browser history.

Handle deleted, unavailable and legacy campaigns gracefully.

Do not let data refreshes unexpectedly change the user's
selected campaign.

BUDGET INDICATORS

Closely reproduce the segmented budget bars.

Implement accurate handling of:

- Normal consumption
- Near-limit consumption
- Exceeded budgets
- Completed campaigns
- Missing allowances
- Zero allowances
- Unknown receipts
- Effective limits
- Accounting exceptions

Do not silently clamp the actual reported percentage to 100%.

An exceeded budget should remain visibly exceeded, including
its numerical overage.

Preserve the distinction between campaign completion and
budget status.

A campaign may be both completed and over budget.

============================================================
8. CAMPAIGN INSPECTOR
============================================================

Reproduce the right-hand inspector from the approved design.

Preserve the hierarchy of:

- Campaign identity
- Execution status
- Repository and revision
- Research objective
- Token consumption and allowance
- Effective limits and exceptions
- Imported history
- Git review and pending changes
- Evaluator resources
- Repository key status
- Execution restrictions and warnings

Map these to genuine existing functionality.

Preserve the original operational detail even where Stitch
has simplified it.

Use compact disclosures, existing secondary views or carefully
styled dialogs to expose additional information.

The bottom action bar should remain readily accessible.

Preserve existing equivalents of:

- Research
- Configure
- Change budget
- Stop permanently

Keep the primary Research action visually prominent.

Keep destructive operations visually separated from ordinary
operations.

Preserve all existing confirmation steps, validation,
authorisation and server-side restrictions.

Do not change the semantics of Research, campaign creation,
approval, pause, resume, start or termination.

Do not bypass any existing safety or accounting mechanism.

Ensure long objectives, repository paths, revisions and error
messages remain readable.

============================================================
9. TRIALS LEDGER
============================================================

Reproduce the full-width technical trials table at the bottom
of the reference.

The table should feel like a professional engineering or
financial workstation.

Preserve available existing information including:

- Campaign
- Operation ID
- Timestamp
- State
- Release
- Evidence digest
- Existing artefact and evidence actions

Use semantic HTML tables where appropriate.

Implement:

- Sticky column headers
- Precise column alignment
- Tabular numerals
- Compact row heights
- Subtle horizontal separators
- Restrained hover states
- Legible technical identifiers
- Correct status colours
- Independent scrolling

Aim to expose approximately 7–9 trial rows at 1920x1080,
depending on actual available space.

Preserve access to full identifiers where abbreviated forms
are used.

Do not display fictional Diff, Trace, Live Log or Pull Request
links where the backend has no corresponding artefacts.

Preserve existing evidence access and trial inspection flows.

Maintain stable scroll position during refreshes.

Avoid rendering an unbounded number of historical records if
the existing data model permits pagination.

============================================================
10. PROCEDURAL THREE-DIMENSIONAL ASCII RENDERER
============================================================

This is the signature visual component of the application.

The Stitch artwork is a placeholder, not the desired final
rendering quality.

The final renderer should be substantially more intricate,
beautiful and technically sophisticated.

The goal is a genuinely three-dimensional branching
computational sculpture rendered entirely through monospaced
characters.

It should look like an intricate research structure suspended
inside a near-black viewport.

Aesthetically, imagine:

- Demoscene graphics
- Procedural mathematical artwork
- Scientific computing visualisations
- Organic branching structures
- Neural dendrites
- Mycelial networks
- Delicate computational filaments
- Three-dimensional ASCII sculptures

The appearance must emerge from the actual structure of ARC's
research exploration graph.

Each campaign should develop a distinctive visual fingerprint.

Do not generate a random decorative tree unrelated to the
research graph.

------------------------------------------------------------
10.1 Investigate upstream projects first
------------------------------------------------------------

Before implementing a graphics engine from scratch, investigate
existing open-source projects which could provide high-quality
components of the rendering pipeline.

Consider projects and approaches including:

- Three.js
- Three.js ASCII rendering examples
- Three.js postprocessing
- WebGL ASCII shaders
- GPU-based ASCII postprocessing libraries
- 3d-force-graph
- d3-force-3d
- Graphology
- ngraph
- Existing WebGL graph rendering engines
- Existing procedural tree and edge layout techniques
- Lightweight shader and WebGL abstractions
- GPU glyph atlas rendering
- Instanced text rendering

These are candidates to investigate, not mandatory dependencies.

Verify their current capabilities directly from source code
and documentation.

Evaluate:

- Visual quality
- GPU acceleration
- CPU overhead
- Maintenance status
- Licensing
- Bundle size
- Integration complexity
- Support for custom graph geometry
- Support for depth-aware character selection
- Support for coloured or semantically highlighted glyphs
- Frame-time characteristics
- Stability under incremental graph updates

In particular, distinguish genuine GPU-based ASCII rendering
from implementations that read pixels back to the CPU and
rebuild HTML or text every frame.

Prefer reusing mature upstream components where they provide
a meaningful advantage.

Do not introduce a heavyweight dependency simply because it
has an ASCII example.

Avoid implementing an entire general-purpose graphics engine.

A lightweight custom shader pipeline on top of an established
graphics library is entirely acceptable.

Direct WebGL2 is also acceptable if it produces a cleaner,
smaller or faster implementation.

Document the main alternatives considered and the reason for
the selected architecture.

------------------------------------------------------------
10.2 Research graph integration
------------------------------------------------------------

Inspect the actual research director graph schema.

Understand node types, directed relationships, ancestry,
lineage, evidence, observations, investigations, hypotheses
and other structures actually implemented in ARC.

Construct the visualisation from genuine campaign-scoped data.

Preserve:

- Stable node identifiers
- Genuine directed relationships
- Branching
- Multiple parents
- Merges
- Cross-links
- Disconnected components
- Relevant node classifications
- Provenance
- Available activity state

Do not assume the graph is a strict tree.

Do not assume it is necessarily acyclic.

Do not manufacture semantic relationships.

Keep immutable research history separate from mutable
execution state.

Do not imply that every completed operation represents a
successful scientific result.

Respect the distinction between model assertions, observations
and independently measured evidence.

Use existing endpoints wherever possible.

If necessary, implement a minimal read-only campaign graph
endpoint.

The endpoint should return only the compact data necessary
for visualisation.

Avoid transferring large research payloads, credentials,
private artefact contents or unnecessary model output.

Keep the data representation versionable and typed.

Where appropriate, support efficient refresh through a graph
revision, ETag, cursor or existing update mechanism.

Do not make a database query per node.

Avoid N+1 query patterns.

Do not repeatedly download the entire graph if efficient
incremental updates are readily available.

If incremental synchronisation would require unnecessary
backend complexity, begin with a compact snapshot and
reasonable change detection.

------------------------------------------------------------
10.3 Graph layout
------------------------------------------------------------

Design a deterministic, incremental and aesthetically pleasing
three-dimensional layout.

This is one of the most important parts of the visualisation.

Do not settle for a generic force-directed ball of nodes.

The desired result is an organically branching, asymmetric
three-dimensional research structure with a recognisable
silhouette.

Research directions should have a coherent spatial relationship
to their ancestors.

Investigate techniques such as:

- Hierarchical radial layout
- Three-dimensional layered layouts
- Deterministic branching angles
- Space colonisation-inspired layout
- Golden-angle distribution
- Spatially constrained force refinement
- Curved branch interpolation
- Component packing
- Hierarchical edge bundling where semantically appropriate

Select an approach based on the actual ARC graph topology.

For example, derive a deterministic backbone from meaningful
lineage relationships for layout purposes, then render secondary
relationships and merges explicitly.

A layout backbone must not remove or alter real graph edges.

Consider condensing strongly connected components for layout
where appropriate while preserving their actual internal
relationships in rendering.

Desired properties:

- Stable structure between page loads
- Deterministic positioning where possible
- Existing branches retain their spatial identity
- New nodes grow naturally from existing positions
- Minimal movement of unrelated branches
- No continuous unstable physics simulation
- Graceful handling of deep chains
- Graceful handling of high fan-out
- Graceful handling of disconnected components
- Graceful handling of cyclic graphs
- Avoid excessive overlap and occlusion
- Avoid collapsing into a dense spherical hairball

Run significant layout calculations in a Web Worker.

Use typed arrays and transferable buffers where advantageous.

Separate graph ingestion, layout and rendering.

Do not perform expensive graph traversal on every frame.

Avoid quadratic work for large graphs where practical.

Use appropriate spatial indexing or approximation if required.

------------------------------------------------------------
10.4 Geometry and visual richness
------------------------------------------------------------

Build an actual three-dimensional geometric representation
of the graph.

Nodes may be represented by compact volumetric forms.

Branches may use smooth splines, tapered geometry, procedural
filaments or other visually appropriate techniques.

Consider:

- Gradually tapering branches
- Denser concentrations around significant junctions
- Curved transitions at branching points
- Fine secondary connections
- Thicker structural branches
- Subtle variation in projected width
- Depth-dependent visual attenuation

The amount of rendered geometric detail does not need to equal
the number of research nodes.

A single real graph edge may be represented by many geometric
samples and hundreds of ASCII characters.

Use this freedom to produce visually rich geometry even for
campaigns containing relatively few nodes.

However, decorative detail must not imply extra research
nodes, fabricated branches or nonexistent relationships.

A campaign containing 38 nodes should still be capable of
producing an intricate, beautiful three-dimensional structure.

This distinction is essential.

------------------------------------------------------------
10.5 GPU ASCII rendering
------------------------------------------------------------

Implement GPU-accelerated ASCII rendering.

Use WebGL2 as the baseline graphics capability.

Prefer custom GLSL shaders or suitable upstream equivalents.

One candidate pipeline:

1. Generate three-dimensional graph geometry.

2. Upload geometry and semantic attributes into GPU buffers.

3. Render geometry into an offscreen framebuffer.

4. Capture the information required for ASCII conversion,
   potentially including:

   - Coverage
   - Brightness
   - Depth
   - Local orientation
   - Surface normals
   - Semantic classification
   - Activity highlights

5. Divide the output into a screen-space grid of character
   cells using the actual glyph aspect ratio.

6. Determine the most appropriate character for each cell
   using the underlying projected geometry.

7. Sample a cached, high-quality monochrome glyph atlas.

8. Composite the resulting ASCII image onto the dark background.

Consider alternative instanced glyph techniques if superior.

Avoid expensive GPU-to-CPU framebuffer readbacks.

Avoid converting an entire canvas to image data every frame.

Avoid rebuilding thousands of DOM text nodes.

Avoid generating a giant HTML string on every animation frame.

Keep the primary rendering pipeline on the GPU.

Pay particular attention to preserving fine branches through
the ASCII conversion process.

A naive single texture sample per cell will lose thin geometry.

Investigate coverage-aware reduction, multiple samples,
appropriate intermediate resolutions or alternative techniques.

Avoid edge flicker and excessive temporal aliasing during
rotation.

------------------------------------------------------------
10.6 Character vocabulary and typography
------------------------------------------------------------

Create a carefully curated glyph vocabulary.

Potential intensity glyphs:

    . , : ; + * # % @

Potential directional glyphs:

    / \ | - = ~

Potential structural glyphs:

    o O x X + * #

Additional suitable characters may be used where they improve
the result.

Prefer a coherent visual vocabulary over random character
selection.

Use projected orientation to improve perceived continuity
of branches.

Use brightness and glyph density to communicate depth.

Consider measuring actual glyph coverage when constructing
the density ramp.

Maintain a consistent monospaced grid.

Use crisp, legible glyphs across device pixel ratios.

The structure should be composed of characters themselves.

Avoid displaying an ordinary smooth graph with an unrelated
ASCII texture drawn on top.

The silhouette should remain recognisable from different
camera angles.

------------------------------------------------------------
10.7 Colour and depth
------------------------------------------------------------

Match the visual language of the Stitch design.

Use:

- Near-black background
- Warm white foreground characters
- Muted grey middle-distance characters
- Dark graphite distant structures
- Selective orange highlights

Use coherent depth-based brightness attenuation to create a
strong impression of three-dimensional volume.

Foreground branches should have visual weight.

Distant branches should become progressively more delicate
without disappearing entirely.

Use orange sparingly for meaningful data-driven highlights
such as genuinely active research directions.

Do not introduce multicoloured rainbow graph gradients.

Do not invent active nodes for visual effect.

Explore subtle lighting and depth cues while preserving the
strict ASCII aesthetic.

Avoid heavy bloom, glitch effects and gratuitous postprocessing.

------------------------------------------------------------
10.8 Camera and motion
------------------------------------------------------------

Implement exceptionally smooth, slow, continuous camera drift.

The intended motion is calm and mesmerising.

It should be possible to leave this dashboard open all day
without the animation becoming distracting.

Use a genuine three-dimensional camera.

Investigate orthographic and gentle perspective projections.

Choose the projection that best communicates the shape.

Frame the structure intelligently.

The graph should typically occupy approximately 70–85% of the
available viewport along its dominant dimension.

Avoid excessive empty canvas.

Do not crop important branches.

Handle unusual graph aspect ratios and tiny graphs sensibly.

Avoid repeatedly resetting or zooming the camera when small
graph updates arrive.

Use smooth transitions for significant framing changes.

Support:

- Automatic camera drift
- Pause Drift / Resume Drift
- Pointer drag to rotate
- Controlled zoom
- Camera reset
- Fullscreen rendering
- Escape to exit fullscreen
- Responsive canvas resizing
- Reduced motion preferences

Do not hijack normal page scrolling.

When the user manipulates the camera, avoid fighting their
input with automatic rotation.

The graph should remain visually compelling when stationary.

Distinguish ambient camera movement from research activity.

Completed or paused campaigns may retain camera drift but
must not display fabricated execution activity.

When genuine new nodes appear, consider smooth branch growth
or restrained entrance transitions.

Do not replay the entire graph growth animation on every
refresh.

------------------------------------------------------------
10.9 Graph toolbar and legend
------------------------------------------------------------

Reproduce the approved graph viewport chrome:

- Exploration Topology title
- Selected campaign
- Genuine node and edge counts
- Pause Drift control
- Fullscreen control
- Compact footer legend

Only display derived graph statistics when their semantics
are well defined.

For example, do not invent a depth metric for an arbitrary
cyclic graph without defining how it is calculated.

The legend must accurately reflect the renderer's symbols.

Avoid additional permanent controls unless genuinely useful.

Do not introduce an extensive graph editing interface,
research steering, replay system or additional product
workflows.

------------------------------------------------------------
10.10 Renderer architecture
------------------------------------------------------------

Build the renderer as an independent module with a small,
explicit lifecycle API.

An illustrative API:

    const renderer = createResearchRenderer(canvas, options)

    renderer.setGraph(graph)
    renderer.setActivity(activity)
    renderer.setTheme(theme)
    renderer.resize(width, height, pixelRatio)
    renderer.setDriftEnabled(enabled)
    renderer.resetCamera()
    renderer.dispose()

Adapt this interface as appropriate.

The graphics module should not depend on Svelte.

Svelte should own application state and renderer lifecycle.

The graphics module should own:

- Camera
- Animation loop
- GPU resources
- Geometry
- Shaders
- Glyph atlas
- Rendering quality
- Interaction handling

The layout worker should own expensive spatial calculations.

Do not route per-frame rendering state through Svelte
reactivity.

Keep the renderer sufficiently decoupled to allow future
experimentation with alternative rendering or layout backends.

Do not introduce Rust/WASM solely for architectural novelty.

If profiling demonstrates substantial CPU-bound layout costs,
consider a Rust/WASM implementation behind the existing
layout interface and justify the additional complexity.

============================================================
11. PERFORMANCE ENGINEERING
============================================================

Performance is an explicit requirement.

This dashboard may remain open for extended periods on laptops
and desktop systems.

Optimise for responsiveness, low idle resource consumption,
predictable frame times and bounded memory usage.

Target:

- Smooth 60 FPS during active camera interaction on typical
  modern desktop hardware for representative graph sizes
- Approximately 20–30 FPS during slow ambient drift where
  visually sufficient
- No continuous rendering when drift is paused and the graph
  is unchanged
- No rendering while the document is hidden
- No rendering while the canvas is offscreen
- No unnecessary network polling in hidden tabs
- Responsive dashboard controls during graph layout
- No accumulating GPU resources or memory leaks

Implement as appropriate:

- requestAnimationFrame scheduling
- Frame-rate limiting
- Visibility API
- IntersectionObserver
- ResizeObserver
- Capped device pixel ratio
- Adaptive render resolution
- Cached glyph atlases
- GPU buffer reuse
- Geometry change detection
- Efficient typed arrays
- Minimal per-frame allocations
- Reduced draw calls
- WebGL context loss and restoration
- Explicit disposal of all resources
- Cancellation of stale layout work
- Cancellation of obsolete requests

Profile before carrying out elaborate optimisation.

Provide benchmarks using representative synthetic fixtures:

- 1 node
- 38 nodes
- 100 nodes
- 1,000 nodes
- 10,000 nodes

Include different topology shapes:

- Deep lineage
- Wide branching
- Dense cross-links
- Multiple components
- Cyclic relationships
- Incremental growth

Measure where available:

- Graph ingestion time
- Layout time
- Time to first rendered frame
- Frame-time percentiles
- Main-thread responsiveness
- GPU resource growth
- Memory behaviour during repeated campaign switching
- Production bundle size

Treat synthetic data as development and test fixtures only.

Do not ship fake graph data in the operational UI.

If large graphs require level-of-detail rendering, ensure
that it preserves the meaning of the underlying graph.

Be honest about benchmark environments.

Distinguish real hardware acceleration from software WebGL,
headless browser emulation or SwiftShader.

Do not claim performance results that were not measured.

============================================================
12. APPLICATION STATE AND DATA SYNCHRONISATION
============================================================

Integrate cleanly with ARC's existing state refresh model.

Avoid introducing unnecessary WebSocket infrastructure if
existing polling is sufficient.

Reuse existing event streaming if available and appropriate.

Ensure that:

- Campaign updates do not recreate the entire dashboard.
- Graph updates do not recreate the WebGL context.
- Unchanged topology does not trigger expensive layout.
- Camera position survives routine updates.
- User input survives background refreshes.
- Open dialogs remain stable.
- Scroll positions remain stable.
- Stale requests cannot overwrite newer campaign data.
- Switching campaigns cannot display another campaign's graph.
- An old worker result cannot replace a newer layout.
- Failed requests do not clear known-good data unnecessarily.

Use explicit loading, empty, unavailable, stale and error states.

Handle controller restarts and temporary connectivity failures
gracefully.

Avoid retry storms.

Do not silently hide errors that affect operational decisions.

============================================================
13. FUNCTIONAL PARITY AND SAFETY
============================================================

Preserve all existing ARC operational functionality.

This includes any functionality discovered during repository
inspection even if it is absent from the Stitch mockup.

Preserve:

- Campaign creation
- Configuration
- Existing Research workflows
- Human guidance
- Investigation management
- Existing graph inspection
- Research priorities
- Budget configuration
- Receipt accounting
- Approval requirements
- Start and pause semantics
- Permanent termination
- Existing confirmation flows
- Imported history
- Git review and pending changes
- Evaluator configuration
- Trial inspection
- Evidence access
- Warnings and restrictions
- Existing authorisation boundaries

Do not modify the research director's decision-making process.

Do not alter the exploration algorithm.

Do not change the Kubernetes scheduling model.

Do not weaken the distinction between approved and unapproved
campaigns.

Do not modify token accounting or budget enforcement.

Do not expose secrets, credentials or private keys.

Render research-generated strings safely.

Treat campaign text, repository metadata, model output,
evidence and artefact content as untrusted display data.

Preserve existing CSRF protection and server-side validation.

Do not create new mutation endpoints unless necessary for
functional parity.

The visualisation must be read-only with respect to the
research graph.

============================================================
14. ACCESSIBILITY AND INTERACTION QUALITY
============================================================

The dashboard should be comfortable to use for extended
periods.

Maintain:

- Readable text contrast
- Visible keyboard focus
- Keyboard navigation
- Semantic controls
- Accessible button labels
- Appropriate dialog behaviour
- Reduced motion support
- Clear disabled states
- Status indications beyond colour alone
- Accessible text summaries of graph state

Support copying technical identifiers.

Ensure truncated values remain independently accessible.

Handle long campaign names, repository paths, technical
descriptions and unusually large numeric values.

Maintain clear visual distinction between ordinary and
destructive actions.

If WebGL2 is unsupported, unavailable or lost, the rest of
the dashboard must continue functioning.

Provide a useful lightweight fallback for the graph viewport,
such as a static rendering or accurate topology summary.

Do not allow the graphics component to compromise the
operability of the research controller.

============================================================
15. VISUAL VERIFICATION AND ITERATIVE REFINEMENT
============================================================

Use Playwright or equivalent browser automation to inspect
the actual rendered application.

Do not treat a successful compilation as sufficient evidence
of completion.

Create a deterministic development fixture corresponding
closely to the approved screenshot so the composition can
be compared meaningfully.

Keep the fixture isolated from production data paths.

Capture screenshots at:

- Reference screenshot dimensions
- 1920x1080
- 1440x900
- 1280x800
- A representative mobile viewport

Compare the implementation directly with the Stitch reference.

Evaluate:

- Overall composition
- Column proportions
- Header height
- Telemetry density
- Campaign card heights
- Typography and font metrics
- Background colours
- Border placement
- Padding
- Budget indicator dimensions
- Inspector alignment
- Button placement
- Ledger row density
- Viewport utilisation
- Scrolling
- Overflow
- Contrast
- Interactive states

Use visual comparison or image-difference tooling where useful.

Normalise browser presentation margins and mask dynamic data
and the procedural graph when performing pixel comparisons
against the static Stitch screenshot.

Perform multiple visual refinement passes.

Inspect each updated screenshot visually.

Identify discrepancies and correct them.

Do not settle for a loosely similar layout.

The finished application should closely reproduce the visual
quality and character of the approved design.

Separately inspect the WebGL visualisation.

Capture it with:

- Small real-world-style graphs
- Medium branching graphs
- Dense graphs
- Multiple viewing angles
- Active campaigns
- Completed campaigns
- Paused camera
- Fullscreen mode
- Incremental growth

Evaluate the ASCII rendering for:

- Character legibility
- Branch continuity
- Depth perception
- Visual complexity
- Silhouette
- Framing
- Temporal stability
- Motion quality
- Colour balance

The graph must look good in motion as well as in individual
screenshots.

If the first renderer implementation looks simplistic,
sparse, noisy, unstable or like a generic network diagram,
iterate on geometry, layout and shader techniques.

Where useful, prototype alternative rendering techniques
against the same graph fixture and choose the strongest
implementation based on visual quality and measured performance.

Do not retain abandoned implementations or unnecessary
experimental dependencies in the final production code.

============================================================
16. AUTOMATED TESTING
============================================================

Add appropriate tests for the new implementation.

Cover:

- Graph data adaptation
- Preservation of genuine topology
- Stable node identity
- Deterministic layout
- Incremental layout stability
- Empty graphs
- Single-node graphs
- Multiple parents
- Cycles
- Disconnected components
- Missing graph data
- Legacy campaigns
- Renderer lifecycle
- WebGL fallback behaviour
- Resource cleanup
- Budget calculations
- Over-budget display
- Unknown receipt handling
- Campaign selection
- Stale response handling
- Existing operational workflows
- Existing confirmation mechanisms
- API errors
- Responsive layout

Add browser-level smoke tests for important user interactions
and visual regressions.

Use isolated test environments and controlled data.

Do not launch real research campaigns as part of testing.

Do not consume live subscription allowances.

Do not perform destructive operations against production data.

Run existing relevant repository tests, type checks, linting
and production builds.

Investigate and correct regressions introduced by this change.

============================================================
17. PACKAGING AND DEPLOYMENT
============================================================

Integrate the frontend into ARC's existing build and packaging
process.

Ensure:

- Reproducible frontend builds
- Production asset minification
- Correct static asset paths
- Content-hashed assets where appropriate
- Correct cache invalidation
- Correct loading of worker bundles and shaders
- No runtime dependency on external CDNs
- No unnecessary production Node.js installation
- Compatibility with existing container restrictions
- Compatibility with existing Kubernetes deployment
- Compatibility with the existing reverse proxy and base path

Verify the production container serves the built frontend
correctly where the environment allows.

Avoid unrelated infrastructure changes.

Do not modify live Kubernetes resources or deploy to production
as part of this task.

Keep the changes ready for normal repository review and
deployment through the established workflow.

============================================================
18. SCOPE BOUNDARIES
============================================================

This is a visual overhaul and a real research graph renderer.

Do not implement the following speculative future features:

- Research replay
- Research inbox
- Historical campaign forking
- Agent observatory
- Campaign comparison
- Research knowledge library
- New research analytics
- Automated research steering
- Additional AI-generated summaries
- New campaign scheduling behaviour
- A new authentication system
- A new general-purpose dashboard framework

Do not turn this into an unrelated architectural rewrite.

Keep the implementation focused.

============================================================
19. FINAL DELIVERABLES
============================================================

Complete the implementation in the repository.

Provide:

1. A concise architecture summary.
2. A summary of the upstream graphics libraries evaluated.
3. The selected rendering architecture and justification.
4. A functional parity checklist.
5. Instructions for running the frontend locally.
6. Screenshots of the finished dashboard.
7. Close-up screenshots of the ASCII graph.
8. A short video of the animated renderer if supported.
9. Performance measurements and test environment details.
10. Production build and bundle size information.
11. Test results.
12. Any remaining limitations or discrepancies.
13. A summary of deployment-related changes.

Do not claim completion solely because the interface renders.

Verify the existing operational functionality, visual fidelity,
graphics quality, performance and production integration.

Work through ordinary implementation blockers autonomously.

Exercise independent engineering judgement.

Prefer simple, maintainable solutions over unnecessary
complexity.

The end result should feel like a bespoke research instrument
built by an exceptional systems engineering team.

I want an application that is genuinely pleasurable to use,
technically impressive, visually distinctive and operationally
trustworthy.
