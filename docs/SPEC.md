# Bloodsport
## A composable game-engine SDK for Blood
**Status:** Proposed greenfield specification, v0.4  
**Targets:** native macOS and browser initially; headless Linux for testing; additional native platforms after validation.

## 1. Product thesis

Bloodsport is a collection of typed, interoperable Blood libraries and platform bindings for building real-time games **and custom game engines**. It supplies the difficult, reusable infrastructure: graphics, physics, animation, input, audio, navigation, assets, and tooling. The developer supplies the world representation, its rules, and how those rules run.

Think of it as a game-engine construction kit rather than an engine with a prescribed architecture. A developer should be able to combine a physics library and renderer with a completely handcrafted simulation, or opt into more batteries-included building blocks. Both are first-class.

Bloodsport is code-first and agent-friendly. A developer and coding agent should be able to discover APIs, create a scene in Blood, run it, inspect it, capture it, modify it and reproduce a bug without operating an external visual editor.

### Design principles

1. **Bindings first.** Mature underlying libraries do their jobs. Bloodsport provides idiomatic Blood interfaces with explicit capabilities, resource ownership, typed errors and versioned ABI adapters.
2. **The application owns the loop.** No required ECS, update order, world schema, timestep or game rules. Optional utilities are composable rather than global.
3. **No invisible runtime.** GPU submission, physics stepping, animation evaluation and audio scheduling occur through explicit calls. A convenience runner may compose them, but must be replaceable.
4. **Use as much or as little as needed.** A developer can import math alone, physics and input together, or the complete default stack. No mandatory renderer for headless simulation; no mandatory physics for animation or graphics.
5. **Native and browser as peers at the API level.** Shared portable APIs where capabilities overlap; explicit backend-specific features where they do not. Don't promise identical performance or deterministic trajectories across backends.
6. **Observable by design.** Make metrics, traces, snapshots, recorded input and rendered frames available to automated tools in cooperating applications. Inspection should not require adopting a framework-owned world.
7. **Reuse first.** Build a new repository with a pinned, vendored Bloodshot source tree as the foundational implementation for reusable Blood-native media, geometry and animation capabilities. Prefer its proven components over new implementations; bind mature external libraries for missing capabilities. Do not reinvent a solver, shader compiler, decoder or mixer merely to use Blood.

### What Bloodsport does not prescribe

The SDK provides capabilities, not application policy. The composition root chooses the data model, timing, ordering of systems, input semantics, collision filtering, AI decisions and state transitions. A consuming package may implement an engine architecture on top of these capabilities and distribute that architecture independently.

## 2. Layering and package boundaries

```text
 Developer-defined engine or game (Blood)
   World model · game loop · systems · rules · content
                          |
               Optional composable utilities
         scene · clock · ECS · actions · character
         pose graph · debug overlays · replay helpers
                          |
              Typed capability interfaces (Blood)
     gfx · physics · input · animation · audio · nav · assets
                          |
              Backend-specific adapter packages
       native C ABI / platform services | browser WASM / JS
                          |
   Vendored Bloodshot + Blood packages / wgpu / Rapier or Jolt / OS / browser
```

Lower layers never depend on the optional utilities or applications. Every optional utility consumes explicit inputs and returns output or mutates caller-owned state. Applications select concrete adapters by composition and may write their own. A backend can expose its advanced features through an extension package without making the cross-platform API dishonest.

### Proposed workspace

```text
bloodsport/
  workspace.blood
  vendor/
    bloodshot/       pinned upstream source, license, notices
    bloodshot.lock   commit, toolchain, dependency versions and hashes
    patches/         minimal isolated, documented upstream adaptations
  packages/
    math/            vectors, quaternions, matrices, AABB, geometry
    platform/        windows, display, clock, filesystem, capabilities
    input/           keyboard/mouse/controller events and bindings
    gfx/             resources, draw/compute commands, surfaces
    physics/         rigid bodies, colliders, queries, constraints
    animation/       rigs, clips, sampling, blending, IK
    audio/           buffers, voices, buses, spatial audio
    nav/             navmesh construction and spatial queries
    assets/          glTF, textures, cooked asset manifests
    debug/           spans, counters, debug geometry, diagnostics
  backends/
    bloodshot-core/ reusable upstream math, geometry, scene and rig adapters
    gfx-native/      native graphics adapter in Blood, on bgpu
    gfx-window/      draws in an SDL window with gfx-native
    gfx-wgpu/        native graphics C ABI adapter
    gfx-web/         browser WebGPU adapter; WebGL2 capability fallback
    physics-rapier/  browser/native adapters
    physics-jolt/    evaluation candidate, independent optional package
    anim-ozz/        skeletal sampling adapter if selected
    platform-native/ desktop window/input/audio services
    platform-web/    canvas/input/audio services
    headless/        clock, input playback, trace and optional physics
  extras/
    clock/          fixed and variable tick helpers
    world/          optional sparse/dense stores and generational IDs
    scene/          transform hierarchy, cameras, mesh instances
    character/      configurable controller, grounding, motion helpers
    action/         generic phase and buffered-input utilities
    pose-graph/     optional animation composition and root motion
    particles/      data-driven emitters, trails and decals
    replay/         generic recording and snapshot protocol
  tools/
    cli/            builds, run, inspect, test, capture, profile
    assetc/         reproducible offline asset processing
    inspector/      optional protocol and live inspector
    skills/         documentation for coding agents
  examples/
    draw/           raw GPU triangle, textured mesh and compute
    physics/        headless and rendered rigid-body playground
    animation/      rig sampling, blending, attachment and IK
    custom-world/   application-owned data and custom update loop
    action/         interactive contact and motion fixture
    platformer/     different world model, different simulation policy
  tests/            binding contracts, parity, resource lifetime, benchmarks
```

Names and syntax are proposals, to be validated against the pinned Blood compiler. Ship packages independently with explicit dependencies; the root workspace is for development and examples, not a required monolithic runtime.

### 2.1 Bloodshot-first implementation strategy (required)

[Bloodshot](https://github.com/anomalyco/bloodshot) is an MIT-licensed Blood-native film and media engine with substantial reusable implementations. Vendor its source at a verified immutable commit as the first engineering step, before implementing duplicate facilities. Bloodsport remains its own SDK: the public contracts are Bloodsport's and application code owns the update loop. Use Bloodshot's available pure components as implementation dependencies, not its film timeline as an application framework.

Bloodshot organizes its code into dependency-ordered batches; its early core contains geometry, materials, scene descriptors and character tooling. Later batches include simulations, audio and verification; host code handles GPU presentation, preview and capture. See the upstream [architecture](https://github.com/anomalyco/bloodshot/blob/dev/ARCHITECTURE.md) and [repository layout](https://github.com/anomalyco/bloodshot/blob/dev/docs/README.md). The following is the initial extraction/adaptation plan; runtime suitability and exact dependencies must be verified at the selected commit.

| Upstream source area | Bloodsport use | Default decision |
|---|---|---|
| `src/core/`, `src/geometry/` | Math, timing utilities, mesh/SDF generation, procedural geometry | Reuse existing pure APIs and tests, with small adapters; prefer offline baking for expensive algorithms. |
| `src/character/rig/`, `solve/`, `motion/`, `mesh/`, `eval/` | Rig definitions, sampling, skeletal/IK solvers, skinning, locomotion building blocks | Prioritize direct reuse and benchmark multiple rigs; retain independent application time and motion inputs. |
| `src/scene/`, `src/shading/` | Lights, camera math, material descriptors, GPU packets, shaders | Reuse data and calculations; adapt submission and real-time shading as needed. |
| `src/sim/particles/`, `pyro/`, `deform/`, `xpbd/` and related solvers | Optional effects, cloth, deformation, fluids and procedural simulation | Selectively reuse kernels that meet interactive budgets; expose explicit step/state or offline cache, not mandatory film evaluation. |
| `src/sim/rigid/` | Existing rigid-body implementation | Test it against the required collision, query, step, constraint and performance contract; prefer a mature Rapier/Jolt binding for the default general-purpose solver unless evidence supports reuse. |
| `src/audio/` and upstream Blood `pkg/audio`, `pkg/sfx` | Buffers, sound synthesis and mixing primitives | Reuse; add low-latency device/streaming adapters and application-controlled scheduling. |
| `src/mac/`, `src/linux/`, `src/win/`, `src/gpu/`, `src/host/ffi/` | Native GPU setup, resource/ABI conventions and platform adapters | Reuse compatible host infrastructure rather than writing another platform layer first. Remove offline-only synchronization from the interactive hot path as appropriate. |
| `src/verify/`, `src/host/capture/`, `src/host/measure/` | Visual QA, frame extraction, diagnostics, profiling and recording | Adapt to application-registered observations and real-time capture. |
| Film timeline, shutter accumulation, compositing/editor and offline encoder orchestration | No required gameplay runtime | Keep available for offline creation and capture, not a mandatory dependency of interactive programs. |

**Dependency and source hygiene.** Record the upstream commit, compiler and package snapshot, original URL, source hashes, LICENSE and THIRD-PARTY-NOTICES in the vendor lock and reuse manifest. Bloodshot's upstream revision may target a different Blood release; choose the first compiler that builds both the vendored modules and native/WASM SDK fixtures. Keep tracked upstream code intact; isolate necessary edits in reviewed patch files, with a deterministic update/build script, upstream file provenance and tests. If the upstream layout prevents an independent package import, extract the smallest tested dependency closure with notices intact and document the extraction. Do not copy unlicensed example content. Do not require the whole film host for a math-only/headless consumer.

**Integration rule.** Every new subsystem starts with a search of the vendored tree and Blood standard packages. Record one of: reuse unchanged, adapt, extract, or implement/bind missing capability, with technical reason and test evidence. Only build an independent equivalent after showing that the upstream version cannot satisfy the required API, portability, frame budget or ownership constraint. Vendor updates are intentional, not automatic; rerun affected upstream and SDK adapter tests and measure regressions.

**First proof, before broad SDK work.** Compile the upstream snapshot on the pinned compiler; load/construct a mesh and sample an upstream rig outside its film evaluator; feed application-controlled time and input through a small native interactive program, then a browser portability fixture. Render and animate at 60 Hz (aim 120 FPS) on real GPU hardware; measure p95/p99 animation/evaluation, GPU time, host overhead and allocations separately at 1, 10 and 50 instances. Record what upstream code is actually used in a machine-readable reuse ledger: paths, license, commit, integration method, build targets, benchmark and missing capability. A successful film render is not an interactive benchmark. If a module misses the frame budget, first narrow/optimize its use, then consider an alternative. This gate is about measured reuse, not an unsupported percentage of code saved.

The primary missing capabilities are interactive input/window integration, application-driven stepping, portable real-time GPU submission, general-purpose physics/navigation bindings and SDK-native observability. Build those around the reused foundation. Preserve independent importability and expose no implicit simulation or film clock.

## 3. API design

### A developer's experience

The following is pseudocode, not verified Blood syntax. The actual public API should follow the language's naming, capability and ownership conventions.

```text
// My application, not Bloodsport:
struct MyWorld {
    actors: Vec<Actor>,
    physics: PhysicsWorld,
    camera: Camera,
    mode: Mode,
    tick: u64
}

fn update(mut world: MyWorld, commands: Commands, dt: f32) {
    apply_my_rules(mut world, commands)
    physics.apply_forces(mut world.physics, world.actors)
    physics.step(mut world.physics, dt)
    resolve_my_contacts(mut world)
    advance_my_state(mut world)
}

fn main() {
    let mut platform = open_platform(...)
    let mut renderer = gfx.create_device(...)
    let mut world = create_my_world(...)
    let mut clock = fixed_clock(60)  // optional convenience package

    while platform.running() {
        let events = input.poll(mut platform)
        let commands = interpret_my_input(events)
        clock.advance_with(platform.elapsed()) {
            update(mut world, commands, clock.dt)
        }
        let frame = extract_my_frame(world, clock.alpha)
        gfx.submit(mut renderer, frame)
        platform.present()
    }
}
```

Another developer might instead use variable-step physics, entirely different storage, a voxel world, no physics, a deterministic grid model, or a headless server. Their code should not fight Bloodsport to do so.

### Public interfaces

Each package exposes:

- Portable types with documented units, coordinate conventions and invariants.
- Explicit resource constructors/destructors and typed handles.
- Typed service contracts for capabilities supplied by the host.
- Explicit functions for submitting operations and receiving results.
- Capability discovery for features that vary by driver or backend.
- Optional diagnostics without imposing a particular entity or scene model.
- Version information and a small compatibility test suite.

Resource lifetime is especially important. Use generation-checked handles or owned objects as appropriate; stale handles must fail safely. Prevent accidental double-free, use-after-free, out-of-bounds views and lingering callbacks. Specify ownership and lifetimes of native allocations, GPU resources and WASM memory explicitly; don't rely on the pre-alpha compiler alone to validate unsafe foreign APIs.

### Thin bindings vs portable abstractions

Two complementary surfaces:

- **Backend bindings**: close to the vendor API, including advanced features. Prefer generated declarations when structurally safe, with handwritten ownership and error wrappers. Avoid unnecessary copies and translation.
- **Portable contracts**: intentionally smaller cross-backend surfaces; semantic differences documented and checked. Use standalone wrappers rather than a giant lowest-common-denominator God object.

For example, a developer may use Bloodsport's portable physics API for bodies and queries and import a specific backend package for features the shared interface does not represent. The advanced feature is explicitly nonportable and does not silently degrade.

## 4. Platform, input and math

**Platform.** Explicit window/surface creation, framebuffer and display metrics, resize and focus events, monotonic time, cursor capture, fullscreen, file access, and capability information. Native clipboard or filesystem access stays behind platform effects. Browser unsupported features report a typed error.

**Input.** Return raw events and a sampled state with timestamps and press/release transitions. Include keyboard, mouse, pointer capture, controller axes/buttons and touch where supported. Optional mapping translates these into developer-defined actions, chords and contextual bindings. Keep input event polling independent of physics and rendering. Do not discard intermediate transitions between frames.

**Math.** Vec2/3/4, quaternions, Mat3/4, transforms, projections, interpolation, rays/AABBs and geometry queries. Reuse verified Blood stdlib/package primitives where practical. Explicit conventions and conversion helpers; no hidden frame or handedness conversion. Test identities, finite values, composition and edge cases with property-based tests.

## 5. Graphics

Provide a typed GPU capability layer close enough to WebGPU to preserve its explicit resource and command model, with a portable subset of functionality. Start by adapting the vendored Bloodshot native GPU and host infrastructure where practical. Use [bgpu](https://github.com/Joseluk/bgpu), a Blood port of wgpu, for missing portable real-time primitives. Its C interface is that of wgpu-native. Candidate browser backend: a small WebGPU adapter; WebGL2 optional fallback with a capability matrix, not a claim of feature parity. Blood's experimental [blood-web](https://github.com/anomalyco/blood-web) includes WebGL2 command buffers and may be usable. A Three.js adapter can offer an optional higher-level prototype renderer but must not become a mandatory dependency on the core GPU API.

### Low-level graphics

- Devices, surfaces, swap/present, buffers, textures, samplers, pipelines, bind groups, render/compute passes, shader assets, command recording and submission.
- Typed descriptors, usage flags, alignment checks, resource ownership, upload/download staging, fences or documented completion semantics, loss/recovery, and backend capabilities.
- Explicit synchronization and lifetime rules. Minimize foreign calls per frame by batching command submission or buffer data.
- Shader WGSL first where supported; define how platform extensions and fallback shaders are supplied. Delegate shader compilation/validation to the backend.
- Readback and performance counters where supported. Debug validation and named resources.

### Optional scene and rendering kits

No mandatory scene graph. Supply separate utilities for transform hierarchies, mesh/material instances, camera transforms, frustum culling, model batching, skinning, lighting, shadow passes, post-processing and particles. Developers can compose these or build an entirely different renderer on the GPU layer. Provide baseline physically based and stylized material examples without forcing a visual style.

### First proof

As part of the Bloodshot interactive proof, bring up native and browser GPU submission with a triangle, then a textured glTF mesh using reused geometry where supported, then independently animated characters with lights/shadows. Demonstrate custom shader and render pass, resize, resize-to-zero, repeated resource destruction and offscreen capture. No official rendering stack is considered proven by a triangle alone.

## 6. Physics

Reuse a mature solver. Initial candidate [Rapier](https://rapier.rs/) provides JS/WASM and C APIs. [Jolt](https://github.com/jrouwe/JoltPhysics) is an alternative with [JoltPhysics.js](https://github.com/jrouwe/JoltPhysics.js) and [C bindings](https://github.com/SecondHalfGames/JoltC). Evaluate both on the APIs required rather than selecting by benchmark headlines. Do not promise C/WASM feature parity until checked.

### Portable physics API

- Explicit world creation with gravity, solver settings, collision groups and material configuration.
- Bodies: static, kinematic, dynamic; creation, destruction, transform/velocity, forces and impulses, mass properties.
- Shapes: primitive, convex, triangle mesh, heightfield, compound; validated geometry and ownership.
- Constraints and joints, sensors, wake/sleep, collision/trigger events, continuous collision detection.
- Ray, shape and overlap queries; filters, hit normals, distances and stable result records. Provide batched calls.
- Explicit step duration and substeps. No global clock or hidden step in rendering.
- Snapshot/restore where the backend supports it; distinguish exact native solver state from re-created portable body descriptions.

Test solver determinism for the pinned build and identical inputs. Rapier documents cross-platform determinism for WASM with deterministic initialization and proper versions; native enhanced determinism has separate requirements. Do not assume Rapier and Jolt produce identical physics. Store backend settings/version with snapshots and replay.

Optional character controller package provides capsule sweeps, grounding, slope/step handling, movement intent and achieved displacement, and configurable acceleration/turn/drag. It returns results to the application; does not dictate movement policy. Allow use of underlying virtual or kinematic character features without forcing one controller strategy.

## 7. Animation

Separate the animation model from the renderer and from the game simulation. A developer can sample an animation in a headless process, use it to drive quantities in simulation, or solely for presentation.

**Core interfaces:** skeletal hierarchy and bind poses; clip loading; sampling at explicit times; local/model transforms; normalized and additive blending; bone masks; event markers; root trajectory extraction; attachment sockets; two-bone and aim IK; stable skinning palette computation. Input and output are typed data, not implicit mutations to an owned scene.

Use the vendored Bloodshot rig, motion, solver and skinning implementations as the starting point. Wrap the independent primitives in the animation API and retain upstream tests; evaluate sampling, blending, retargeting, skinning and IK in the interactive proof with application-controlled time. Evaluate [ozz-animation](https://github.com/guillaumeblanc/ozz-animation) only for missing compressed-clip/playback capabilities or a measured performance gap; establish C ABI and WASM feasibility if needed. Avoid parallel implementations of the same animation kernel without evidence.

**Optional pose graph:** state transitions, blend trees, layered motion, synchronization, root motion, foot locking, retargeting, motion warping and multi-point constraint solving. It is a library called by application code. Provide sampled joint transforms and requested displacement along with diagnostics; the application may feed actual displacement and contacts back to the graph.

Demonstrate independent authored rigs and clips with stable attachment and foot placement. An optional interaction utility handles swept volumes and animation marker windows; the application owns what any contact means. Do not bake action types, damage or character rules into the animation package.

## 8. Audio, navigation and assets

### Audio

Backend services for audio output and streaming, buffers, decoded clips, emitters, listener, mixing, buses and effects where supported. Explicit timestamped play/stop/parameter updates. Pool voices, handle device changes and report capabilities. Reuse Bloodshot and Blood audio/sfx buffers, mixing and DSP primitives where compatible; bind native device output and Web Audio for the browser. Use mature decoders where necessary. No music or effects generated automatically by the runtime; content supplied by the application.

### Navigation

Use one Blood engine on every target: [bnav](https://github.com/Joseluk/bnav), a port of [Recast/Detour](https://github.com/recastnavigation/recastnavigation), kept in `packages/bnav`. Expose mesh build configuration, tiled navmeshes, nearest point and path queries, off-mesh links, filters and crowd/avoidance where supported. Navigation returns geometry/intent suggestions; callers decide which actors exist, what they want, and how they move. No dependency on the optional ECS or character controller.

### Assets

Start from Bloodshot’s geometry and glTF/GLB implementation; adapt its loaders/exporters to separate reusable asset data from film evaluation. Use glTF/GLB as the first interchange format; provide data-oriented import of meshes, clips, skeletons, materials, textures and hierarchy, without forcing an engine-owned world. Offline cooker for compression, clip conversion, collision proxies and navmesh baking. Typed manifests and content hashes. Resource handles and explicit async load/status/cancel APIs, with no implicit network dependency. Validate scales, weights, indices, finite transforms, references, texture limits and version/format. Support any underlying file/transport through an application-provided asset service.

Track origin, license, notices and modifications. Sample assets must be original or appropriately licensed; code license does not imply art license.

## 9. Optional runtime building blocks

Each is independently importable and works with user-owned state. The following are conveniences, not requirements of the core.

| Utility | Provides | Consumer chooses |
|---|---|---|
| Clock | Fixed tick accumulator, interpolation, variable-step helper | Rate, max catch-up, pause, stepping |
| World storage | Generational IDs, dense components, typed queries, structural change buffers | Entities, components, iteration and scheduling |
| Scene | Transform graph, cameras, visibility, instances | Scene structure, draw order, render strategy |
| Actions | Phase timers, transition guards, buffering and cancellations | Actions, rules, costs, input semantics |
| Spatial | Shape sweeps, overlap samples, contact deduplication | Interpretation and responses |
| Character | Grounding, intent-to-displacement, separation helpers | Character movement and force policy |
| Animation graph | Blend trees, masks, motion extraction and IK | Poses, state selection, graph evaluation order |
| Particles | Emitters, pools, trails, decals and lifetimes | Materials and visual effects |
| AI | Generic scoring, state machines and observation helpers | Perception rules, evaluation cadence and strategy |
| Replay | Input/event logs, checkpoints, hash utilities | World serialization, ordering, deterministic behavior |

A developer using only graphics and math pays no runtime cost for this layer. A complete example stack can compose these helpers with a default topology, but its loop must live in the sample/application and be readable.

### Example of a custom engine built from the SDK

A developer may create an entity model with transforms, physics handles and render metadata, implement a simulation scheduler, then bind it to physics and scene extraction. Another can write a tile-based deterministic world, omit the physics package, and use the graphical backend for rendering. Both should compile using a shared package set, and neither should modify Bloodsport itself.

## 10. Interoperability, ABI and build

Blood compiles native and WASM and has a C ABI. The language's upstream project warns that it is still pre-alpha. Version-sensitive behavior, ownership gaps and FFI quirks are material project risks.

- Pin a verified release compatible with the vendored Bloodshot snapshot (evaluate the upstream required release and v0.0.25 at bootstrap) and lock dependencies. Use a small reproducer for compiler defects; isolate them within adapters.
- Native: narrow C ABI, vendor headers and libraries pinned, explicit calling conventions and layouts, native static/shared library packaging and cleanup. Prefer a tested C wrapper when calling C++ or Rust.
- Browser: freestanding WASM with a thin JS host and typed shared buffer protocol. Public game/engine code is Blood. Browser JS is infrastructure, not hidden application policy.
- Buffer records use fixed-width scalars, version, lengths and capacities. Bounds checks and view refresh after memory growth. Batch queries and draw submissions; avoid per-object/per-bone host crossings.
- Establish a safe wrapper for external services where direct FFI mocking is unavailable. Pure Blood tests exercise portable contracts, while integration tests run real native and browser libraries.
- First-pass WASM is single-threaded. Later evaluate native parallel jobs and browser workers where supported. No mandatory SharedArrayBuffer or cross-origin isolation.
- Backend selection is explicit at composition time or build configuration. Ship capability matrices for supported implementations and report missing features distinctly.
- Maintain ABI conformance tests, version negotiation, data-format evolution and documented upgrade procedures. No promise of source compatibility before stable release.

## 11. Agent-first tooling

The SDK's distinguishing feature is that an agent can understand and verify the system it builds without inferring everything from screenshots. The application need not use Bloodsport ECS to expose telemetry.

Reuse Bloodshot visual verification, GPU readback, measurement and capture utilities where they fit interactive workloads. Provide an optional instrumentation protocol with structured spans, counters, event records, named data streams and user-registered inspectable objects. A developer defines what state is visible and serializable; the inspector never guesses the shape of the world or mutates it without an explicitly exposed operation. Collect GPU timing, CPU phase timing, solver/animation debug geometry, resource counts and rendered frames where available.

### Proposed CLI

| Command | Function |
|---|---|
| `bloodsport new --template minimal` | New Blood application with explicitly composed host capabilities |
| `bloodsport check` | Compiler, ABI and asset validation |
| `bloodsport run --example custom-world` | Run application with selected backend and optional inspector |
| `bloodsport test --scenario name` | Run developer-defined tests with real backend or explicit mocks |
| `bloodsport inspect --stream name --ticks 240:310` | Read application-registered data and traces |
| `bloodsport capture --fps 60` | Capture actual unique frames, metadata and optional input/trace |
| `bloodsport replay path` | Feed recorded inputs and optional checkpoints to registered replay entry point |
| `bloodsport compare baseline candidate` | Synchronized footage and comparable metrics |
| `bloodsport bench --fixture physics50` | Run reproducible fixture with configuration and hardware manifest |
| `bloodsport build --target web` | Produce deployable browser build |

These are planned tools, not existing commands. Application code registers optional scenario, snapshot, renderer and inspector hooks. For arbitrary applications, replay can only reproduce results if their simulation and backend are deterministic. Verify hashes when registrations support it; otherwise identify the limitation rather than promising determinism.

Expose the CLI through a small MCP interface if useful. Agents can query capabilities, choose an example, execute a scenario, submit input events, read observed state and compare output. Never silently substitute a state-mutating test for real gameplay input or software-rendered stills for real GPU measurements. A headless simulator is invaluable but is not proof that animation or visual presentation is good.

Hot reload is opt-in. Asset/tuning changes can be applied by a registered reload callback; for code changes the host may restart and restore a compatible application snapshot if supported. No automatic incompatible state migration or reliance on undisclosed global state.

### Documentation

Each package ships a short capability guide, full API reference, a standalone example, limitations and a test matrix. Development agents receive a concise skill explaining package selection, backend tradeoffs, how to reproduce issues, and what constitutes acceptable evidence. No mandatory visual editor or proprietary authoring flow.

## 12. Acceptance criteria and performance targets

Proposed budgets; measure the first runnable baseline and document actual hardware, compiler, optimization, backend, asset and scene configuration. Avoid presenting target numbers as achieved results.

| Fixture | Initial target |
|---|---|
| Minimal graphics | Native and browser real GPU output, correct resize and cleanup |
| Independent use | Physics-only headless program and gfx-only program require no optional world/runtime |
| Custom world | Two applications implement materially different storage and update models using the same packages, without engine modifications |
| Physics | Body, sensor, query, CCD, filter and destroy conformance; 10,000-step deterministic replay on the same verified backend/settings where supported |
| Animation | Two distinct rigs, blending, sampling and skinning; zero invalid transforms, attachments within 2 cm in reference fixture, planted-foot RMS drift <=3 cm with optional correction |
| 1440p single-character sample, Apple M4 Pro | 60 FPS floor target, p95 frame <=16.67 ms, aim 120 FPS at fixed quality |
| 50 animated instances and bodies | 60 FPS target at 1440p; report p95 simulation <=4 ms target, CPU/GPU timing separately, allocations and bridge calls |
| Input | Legal immediate feedback begins within two display frames of input under reference load |
| Capture | 30/60 distinct frames per second in controlled benchmark; no duplicate-frame inflation |
| Resource lifetime | No crash, NaN or unbounded resource growth over repeated create/destroy and 30-minute soak |
| Iteration | Warm tuning reload target <=3 seconds; cold and incremental compiler times reported separately |
| Merge checks | Target <=2 minutes bounded core tests; full GPU/platform matrices and soak benchmarks on explicit invocation |

Inspect normal-speed and slow-motion evidence of the interactive fixtures. A green test suite verifies contracts, not aesthetic quality. Prefer small coherent samples over placeholder content. Capture actual hardware GPU measurements where available; headless software results must be labeled accurately.

## 13. Implementation roadmap

Calendar estimates are rough ranges for a small coordinated team of parallel agents with an engineering owner, access to target hardware and approved dependencies. Compiler, binding and platform risks may extend the schedule. Workstreams can overlap after interface agreements.

| Gate | Scope and required evidence | Rough effort |
|---|---|---|
| G0: vendor and feasibility | New workspace; pinned Bloodshot commit and compatible toolchain, dependency/license audit, reuse ledger, compile upstream, native hello, browser WASM buffer round-trip, native FFI call. First application-driven mesh and rig sample. | 1–3 days |
| G1: interactive reuse proof and core bindings | Integrate reused math/geometry/rig and GPU host paths. Application-driven mesh/rig scene at 60–120 Hz target, measured 1/10/50 instances; input, triangle, falling body and headless step. Verify resource cleanup, ABI and browser support. | 3–7 days |
| G2: complete core capabilities | Adapt reused GLB loading, skeletal sampling, blend/skin, materials, effects, audio and diagnostics; fill missing audio/nav/backend bindings. Each package has standalone executable, conformance suite, license/provenance and docs. | 1–3 weeks |
| G3: custom-engine proof | Application-defined worlds and loop variants; interactive contact/animation and distinct non-physics sample; optional utilities exercised but not required. Inspect/capture/replay through registered hooks. | 1–2 weeks |
| G4: reusable SDK alpha | Package/version tooling, documented public APIs, reference optional composition, hot reload hooks, performance/scale and portability tests. | 2–4 weeks |
| G5: expansion and hardening | Backend features and parity, broader platforms, asset formats, enhanced optional utilities, versioned compatibility and performance. | Months, incremental |

The first graphics/physics bindings can be demonstrated within days. A credible useful SDK takes weeks; a broad mature platform takes months or longer. Do not equate an early proof with production hardening.

### Parallel backlog

| Workstream | First deliverable | Dependencies |
|---|---|---|
| Foundation | Vendor Bloodshot, compiler/source lock, reuse ledger, upstream compile/test, capability/error/handle conventions, package CI | none |
| Platform + input | Native window/input, browser canvas/input, headless clock service | Foundation |
| Graphics | Reuse Bloodshot host/geometry; real native and browser GPU triangle, buffer/resource validation, mesh and interactive frame budget | Foundation/platform |
| Physics | Headless body/query, collision tests, browser and native adapter proof, solver selection | Foundation |
| Animation + assets | Reuse Bloodshot rig/skin/mesh/GLB; measure sampling at 1/10/50 rigs, test independent fixtures and import validation | Foundation/math |
| Audio + nav | Reuse Bloodshot/Blood DSP; audio buffer playback and navmesh query, explicit backend capabilities | Foundation |
| Tooling | Adapt Bloodshot GPU capture and QA, CLI, generic inspection protocol, replay hook and metrics | Foundation/host contracts |
| Optional extras | Clock, world, scene, pose graph and character helpers | Respective public contracts |
| Integration | Custom-world and distinct reference applications; A/B and performance gate | Verified capability packages |

Work in separate branches/worktrees, keep ownership clear, coordinate public interface changes with one owner, and integrate through real runnable examples at each gate. Keep routine CI minimal and run affected tests locally. No second implementation of a core backend without a specific measured reason.

## 14. Dependency candidates and risks

| Candidate | Role | Notes |
|---|---|---|
| [Blood](https://github.com/anomalyco/blood) | Primary language, native/WASM, typed services | Pre-alpha, pin compiler; validate FFI and runtime features |
| [bgpu](https://github.com/Joseluk/bgpu) | Native GPU | Blood port of wgpu with the wgpu-native C API; Metal/Vulkan/D3D12 backend capabilities |
| [blood-web](https://github.com/anomalyco/blood-web) | Experimental browser graphics/audio host | WebGL2 command buffers; evaluate maturity separately |
| [Three.js](https://github.com/mrdoob/three.js) | Optional browser scene/rendering adapter | Not core SDK dependency |
| [Rapier](https://rapier.rs/) | Initial physics candidate | JS/WASM and native C routes; check builds and determinism |
| [Jolt](https://github.com/jrouwe/JoltPhysics) | Alternative physics adapter | C wrapper/WASM feature audit and comparative fixtures |
| [ozz-animation](https://github.com/guillaumeblanc/ozz-animation) | Fallback or complementary sampling/compression | Consider only distinct missing capability or measured gap in Bloodshot implementation; C ABI/WASM spike |
| [Bloodshot](https://github.com/anomalyco/bloodshot) | Foundational pinned vendored source; reuse geometry, rigs, skinning, scene/materials, selected solvers, audio and QA | MIT upstream code; verify per-file notices and compiler compatibility; adapt and benchmark the interactive subset; preserve upstream patch history |
| [Recast/Detour](https://github.com/recastnavigation/recastnavigation) | Navigation | Ported to Blood in `packages/bnav`; no C++ or JavaScript |

Audit pinned source versions and licenses; keep third-party notices and reproducible lockfiles. Recommend MIT for original SDK code if open-source release is chosen. Host adapters may include minimal C/C++/JS/Rust glue where underlying Web or native API demands it. SDK authors should not hide those costs or semantic differences.

| Risk | Mitigation / stop condition |
|---|---|
| Pre-alpha compiler failures | Pin release and create minimal repro; do not advance until required native/WASM ABI and resource lifetimes are reliable |
| Bloodshot offline coupling or performance | Isolate reusable pure dependency closures, test interactive 1/10/50-instance workloads and portability; make offline-only features opt-in, record measured reasons for replacements |
| Excessive abstraction or accidental engine policy | Independent-use and custom-world tests; optional libraries only, clear dependency direction |
| Memory and FFI safety | Explicit ownership, narrow adapters, bounds and generation checks, stress tests; test both backend implementations |
| Cross-boundary overhead | Batch operation records, contiguous buffers and profiling; change interfaces based on measurements |
| GPU feature divergence | Explicit capability flags and extension APIs; no silent fallback or untested platform claims |
| Asset or runtime incompatibility | Validate formats and pinned dependencies, independent assets and documented limitations |
| Insufficient scope discipline | Complete standalone capability proofs before building larger convenience packages |
| Tooling assumes a world schema | Generic registered events, typed hooks and streams; inspect arbitrary cooperating applications |

## 15. Definition of the first release

Bloodsport v0.1 is successful when a developer can:

1. Build a native or browser Blood program from a clean checkout with a reproducible vendored Bloodshot snapshot, verified license notices and a tested reuse ledger.
2. Import only desired packages and explicitly choose concrete capabilities/backends.
3. Create and control graphics, physics, animation, input, audio and navigation through typed APIs and documented resource lifetimes.
4. Write their own world model, rules, loop and scheduling with no framework restrictions.
5. Opt into convenience utilities individually without adopting a global runtime.
6. Run headless tests and inspect, capture and replay an instrumented application with documented limits.
7. Study multiple small reference applications, including two with genuinely different architectures, without copying hidden engine code.

The first demonstration is not a game built into Bloodsport. It is the evidence that someone else can use Bloodsport to build their own game engine.

## Primary references

- [Blood language, version and stability](https://github.com/anomalyco/blood), [FFI/WASM guide](https://github.com/anomalyco/blood/blob/dev/docs/guide/ffi.md), [releases](https://github.com/anomalyco/blood/releases)
- [Bloodshot architecture](https://github.com/anomalyco/bloodshot/blob/dev/ARCHITECTURE.md), [blood-web](https://github.com/anomalyco/blood-web)
- [wgpu-native C API](https://github.com/gfx-rs/wgpu-native)
- [Rapier JS determinism](https://rapier.rs/docs/user_guides/javascript/determinism/), [native C determinism](https://rapier.rs/docs/user_guides/c/determinism/)
- [Jolt architecture](https://github.com/jrouwe/JoltPhysics/blob/master/Docs/Architecture.md), [Jolt C wrapper](https://github.com/SecondHalfGames/JoltC), [Jolt WASM](https://github.com/jrouwe/JoltPhysics.js)
- [ozz-animation](https://github.com/guillaumeblanc/ozz-animation), [Recast WASM](https://github.com/isaac-mason/recast-navigation-js)
- [Ludra](https://github.com/ersingvn/ludra) and [Three.js Game Skills](https://github.com/majidmanzarpour/threejs-game-skills) are examples of agent-oriented tooling patterns, not prescribed SDK dependencies.
