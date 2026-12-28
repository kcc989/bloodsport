# Headless animation and mesh proof

For an independently installed WebGPU app with two posed rigs and three morph meshes, see the [clip gallery](gallery/).
For live GPU palette playback, CPU frame uploads and measured pass costs, see [surface playback](playback/).
For caller-selected sampling rates, marker and root-motion checks and 200-rig measurements, see [sampling budgets](rates/).
For crossfades interrupted during playback, velocity carry and tracking error, see [pose transitions](interrupt/).

From the repository root, use the foundation prerequisites plus Python 3.

```sh
scripts/bootstrap.sh
examples/animation/run.sh
```

The runner verifies source hashes and exact excerpts, stages the four packages
and example in a temporary Blood 0.0.25 workspace, runs check and test, then
builds and runs a native executable. Set BLOOD to an absolute compiler path to
override the bootstrapped tool. The isolated workspace needs no other SDK packages.
To use the API in another workspace include backends/bloodshot-core (package
bloodshot), packages/animation and/or packages/assets as members. Declare
the corresponding dependencies as in [package.blood](package.blood).

## Contracts and limits

- `animation.sample` takes a parent-first 2D hierarchy, dense clip, time in
  seconds, bind-to-clip weight in [0,1], scratch and output. Keys are unwrapped
  local radians. Samples clamp to endpoints and interpolate linearly. The
  sampler validates all timestamps and the angles in the sampled interval.
  Keep separate poses per rig. A tip is a model-space attachment point.
  Each call scans the times and walks the bones, without heap allocation.
- `animation.reach` solves two links with caller-selected bend, softness
  and stretch. `bloodshot.rotation_keys` converts frame-major orthonormal
  3D matrices to continuous xyzw quaternion keys for export. This is a
  skin encoder primitive. The runtime path is described below.
- `assets.load_glb` accepts application-owned bytes and a zero-based mesh and
  primitive index. It returns an owned local triangle mesh with positions,
  normals, bottom-left UVs and indices. Only the requested dense TRIANGLES
  streams from one embedded buffer are decoded. Absent normals are generated.
  Scene transforms, materials, colors, skin weights, animations and required
  extensions are ignored. Use trusted, size-limited input. This is a subset
  reader and cannot validate an entire asset. The independent demo triangle
  and the indexed round-trip fixture are original test data.

## Native sampling measurements

One Linux x86-64 Xeon Platinum 8573C run, Blood 0.0.25 default build,
Clang 19.1.7. Mean nanoseconds per application frame over 10,000 iterations,
including phase calculation, interpolation, FK and tip checksum. Rig instances
share a three-key clip, use independent root positions and phases and keep
distinct output slices. Loading, IK, rendering and frame pacing are excluded.
These figures characterize a short CPU loop, with no claim about graphics FPS.

| Bones per chain | 1 rig | 10 rigs | 50 rigs |
| --- | ---: | ---: | ---: |
| 2 | 37 | 396 | 1,949 |
| 22 | 268 | 2,728 | 13,780 |

## Source record

[Bloodshot](https://github.com/anomalyco/bloodshot/tree/9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96)
at [the repository pin](../../vendor/bloodshot.lock), copyright 2026 Anomaly,
[MIT license](../../vendor/bloodshot/LICENSE) and
[third-party notices](../../vendor/bloodshot/THIRD-PARTY-NOTICES.md).
Keep those notices with redistributed sources.

[Source hashes](../../backends/bloodshot-core/sources.sha256) and
[extraction ranges](../../backends/bloodshot-core/verify.py) cover the complete
rig/bones file with its six tests, matrix and skin rotation helpers, GLB
accumulator, vector and mesh operations and glTF document, accessor and triangle
decoders. Excerpts retain upstream symbols with blank lines between ranges.
The separate adapter supplies the minimal error type and checked entry points.
No film evaluator, host, asset files or package snapshot is needed.

## Deform a 2D mesh

[puppet.blood](puppet.blood) binds a six-vertex strip once with
`animation.bind_puppet`. The application supplies explicit times to
`animation.sample` and passes the resulting poses to `animation.deform`.
Target slots can also come directly from the application. Each instance keeps
its own output slices. The bind data and topology are shared.

`animation.write_xy` writes model-space XY in vertex order, two contiguous
float32 components per vertex (stride 8 bytes). Use the original triangle
list with these positions. The caller chooses projection, index format,
upload and submission. The example projects the final strip frame to pixels and
submits 4, 40 or 200 binding-4 triangle records through gfx.submit, verifying
the output after timing. The animation package has no graphics dependency.
There is no GPU upload or rendered result in this proof.

On the same CPU and compiler as above, 10,000 frames of sampling, deformation
and XY packing averaged 104 / 1,026 / 5,322 ns per frame at 1 / 10 / 50
instances. This small strip has four pinned and two free vertices. Timing
excludes bind and GPU work. The two-rig test checks zero heap allocations
during pose evaluation, deformation and packing.

The source verifier additionally checks complete, unchanged
`src/character/rig/puppet.blood` and `puppet_graph.blood` from the same MIT
snapshot, including all nine tests. They implement the bind-time geodesic
neighborhoods and sparse similarity fit. This technique is specific to 2D.

## Sample a 3D GLB skin

The root workspace also runs this proof with `blood run demo.main`.
[skin3d.blood](skin3d.blood) builds an original GLB in memory. The parent
translates along Z and the child rotates around a hinge at X = 1. At one
second, the hinged vertex reaches (1, 1, 1) and the half-weighted vertex
reaches (0.5, 0.5, 1). The test verifies both against caller-owned buffers
and checks that sampling and skinning allocate nothing.

1. Call `assets.load_skin(bytes, node, primitive, clip)` once. Indices are
   zero-based. Pass `.None` for a bind-only load or `.Some(index)` for a clip.
   Keep the returned asset read-only. Share it among instances.
2. Supply one transform per node and one per joint to `animation.sample_skin`
   with time in seconds. All tracks clamp at their endpoints. LINEAR rotation
   uses shortest-arc quaternion interpolation. The world-space palette is
   joint world transform composed with inverse bind, in skin.joints order.
3. Call `animation.skin_positions` with the original positions, influences,
   palette and separate output positions. Each row blends up to four transformed
   positions. No extra mesh-node transform is needed. Discard outputs on error.

The importer accepts arbitrary node order, validates single-parent acyclic
forests and preserves file indices. It requires one embedded GLB buffer,
dense triangles, uint8/uint16 JOINTS_0 and either float32 or normalized
uint8/uint16 WEIGHTS_0. Encoded integer weights must sum to exactly 255
or 65535 per vertex. Joints, weights and float32 tangents may be interleaved
using four-byte-aligned offsets and strides up to 252 bytes. Inverse binds
and clip channels use tightly packed streams.
It accepts optional float32 MAT4 inverse binds and a selected LINEAR, STEP or CUBICSPLINE translation,
rotation or scale clip with increasing nonnegative float32 times. Matrix nodes cannot
be animated. Additional weight
sets, required extensions, sparse streams and other channel kinds are unsupported.
Use the [optional morph loader](morph/README.md) for weight tracks. This reader omits material processing and GPU
skinning. Use trusted, size-limited data. This reader is not a full validator.

At the source pin above, `geometry/io/gltf3d.blood` rejects skinned nodes in
`glb_local` and `character/mesh/skin.blood` writes GLB for specific rigs.
The adapter reads missing metadata alongside the upstream GLB document,
uses upstream local transforms after separating the skin reference, and
reuses upstream mesh and float decoding. The verifier also covers
`geometry/mesh/transform3d.blood`, `scene/camera/viewfinder.blood` (dot product)
and `sim/rigid/math.blood` (quaternion interpolation). Hierarchy traversal,
palette assembly and the weighted sum are SDK glue.

The isolated native build on the CPU above averaged 152 / 1,493 / 7,469 ns
per frame for 1 / 10 / 50 instances over 10,000 frames. Each has three
nodes, two joints, two tracks and only three vertices. Measurement includes
track sampling, palette evaluation, position skinning and checksum. It excludes
loading, rendering and upload. Larger meshes need separate measurements.


### Pose and draw contract

Use world transforms in original node order and palette entries in
`skin.joints` order. Both are arrays of `bloodshot.Transform3D`. To serialize
one entry as a column-major float32 matrix, write columns X, Y and Z with
W = 0, then origin with W = 1. A palette maps bind positions directly into
world space. Apply the camera projection separately. These are Blood values,
so pack the floats explicitly before transfer to a shader.

Use `animation.skin_frames` with the original mesh normals and optional
`asset.tangents` to produce world-space shading frames. The blended linear
map transforms tangents, its inverse transpose transforms normals and the
determinant sign updates tangent handedness. Singular frames fail. For meshes
without tangents, pass empty tangent buffers. Keep the original mesh indices
and UVs. No graphics dependency or implicit submission is required.

### Blend clips and extract root motion

[check_blend](skin3d.blood) uses two clips with the same node IDs. Call
`animation.sample_locals` on each asset with independent timestamps, then
`animation.blend_locals` with a weight and a per-node mask in [0,1]. An empty
mask selects all nodes. The resulting local translations and scales interpolate
linearly and rotations follow the shortest arc. `animation.pose_skin` evaluates
the chosen target hierarchy and inverse binds. Static matrix nodes retain their
original affine transforms. The caller supplies compatible rigs and distinct
buffers. This API does not retarget skeletons.

`animation.root_motion(asset, root, start, end)` returns the root translation
difference in the parent frame and the relative quaternion satisfying
`start_rotation * delta = end_rotation`. The endpoints clamp independently.
Split looping intervals at the wrap and combine the deltas in order. The
application decides whether to apply motion and how to compensate its local
pose. No clock, collision response or contact state is implicit.

Use `animation.node_motion` for an animated skeleton root below an
imported axis conversion. It measures the same local delta and excludes
ancestor movement. Convert parent axes explicitly before applying it to
another skeleton.

`animation.marker_span(markers, duration, start, finish, include_start)`
returns the half-open index range `[first,end)` of application-defined
markers crossed by one local segment. Supply sorted `Marker { time,id }`
values in seconds in the closed clip range. The destination is included.
Pass false for ordinary updates to avoid repeating a marker at the prior
endpoint. Pass true on initial entry or restart to include that timestamp.
An unchanged time with false produces an empty span. For `reverse`, walk
from end toward first, decrementing before each read. Equal timestamps
follow authored order forward and the opposite order backward. Split
wraps explicitly and decide how to handle distinct markers at both ends.
The function validates the full slice without allocating or invoking
callbacks. The [two-rig sample](../assets/rigs/main.blood) combines this
query with root deltas, retargeting and an application-selected transition.

The [indexed skin example](../skin/README.md) exercises the same palette
evaluation on a 17-joint GLB in native code and browser WASM.

### Optional 3D reach

[check_contact](contact.blood) supplies 61 hip positions and an explicit
stationary contact. It verifies the skinned toe, knee and hip at each frame.
The application chooses the goal and pole. No terrain probe, gait detection
or automatic foot locking occurs.

`animation.reach3d` places the verified `bones.blood` two-link solver in a
3D plane. A positive bend points toward the supplied pole. The returned
world frames point along local +X. +Z is the plane normal. The frames are
unit length even when stretch is requested, so use the achieved joint
positions to recover stretched lengths. Unreachable goals follow Bloodshot's
clamp, softness and stretch rules. If the goal coincides with the root or
the normalized ray/pole cross product has length below 1e-5, choose another
reference plane. The API returns a geometry error for those cases.

Upstream `src/character/solve/ground_leg.blood` uses fixed rig indices and
temporal filters over an entire take. This adapter uses the independent
analytic kernel directly for single poses.

### Cubic tracks and masks

`asset.duration` is the largest input timestamp in the selected clip, in
seconds from zero. A bind-only load reports zero. Sampling clamps per
channel. Looping and time remapping are application decisions. To blend one
branch, call `animation.subtree_mask` before `animation.blend_locals`. Its
output uses original node indices and excludes unrelated trees.

CUBICSPLINE consumes glTF triples of incoming derivative, value and outgoing
derivative. The implementation reuses the verified Hermite basis from
`src/core/color/curve.blood` at the pin above. Authored slopes replace the
color slope estimator and the color clamp is omitted to preserve overshoot.
Quaternion channels interpolate the four signed components before
normalization. An undefined rotation fails with `SkinError.Track`. The hinge
fixture tests a two-second segment, quaternion normalization, a malformed
triple count and a non-finite derivative.

### Multiple skins and socket constraints

`assets.load_skins(bytes, selections)` accepts ordered `bloodshot.SkinSelection`
values. Each identifies the mesh node, primitive and optional clip. The two
JSON schemas are decoded once per batch. Results own their node, track, mesh
and influence arrays separately, even when two requests share a mesh. A bad
request fails the entire batch. Keep the input trusted and bound the number
of selections to the application's memory budget.

An `animation.Socket` is a node ID and a local affine offset.
`animation.socket_world` composes that offset with the evaluated node world
frame. Use the node array, as an inverse-bind palette would offset the socket
twice. `animation.pin_socket` adjusts a TRS node's local translation to move
the socket toward a world goal. It preserves orientation and scale, so it can
change bone length. Supply matching world and local poses, then call
`animation.pose_skin` after each adjustment. Keep parent-first ordering when
applying several pins. Matrix nodes cannot be edited. Singular parent transforms
are rejected using the verified `src/host/viewer/viewer_pick.blood` inverse
and vector helpers, whose absolute determinant cutoff is 1e-12.

[check_sockets](attachments.blood) checks full and partial weighting on
independent hierarchies for 121 poses, plus singular and missing-primitive
failure tests. The [large-mesh check](../skin/profile/pair.blood) exercises
two independent clips against the same 10,280-vertex bind mesh.

### Composing a pose graph

Run `examples/animation/run.sh` to execute [graph.blood](graph.blood).
The application wires reusable operations in the animation package. It
owns the clock, transition decisions, clip IDs, masks and scratch buffers.
No runtime graph manager or extra dependency is required.

* `blend_axis` selects adjacent indices and a linear weight from strictly
  increasing finite keys. Out-of-range inputs hold the nearest endpoint.
* `transition` returns the source and destination IDs and a clamped weight
  at an explicit time. Zero duration cuts immediately at the start.
* `synchronize` maps elapsed seconds to the follower's looping time using
  positive periods. Negative elapsed time wraps. Add the clip start to
  this result when the first key is offset.
* `additive_locals` adds weighted translation and scale differences and
  postmultiplies the base rotation by a shortest-arc interpolation from
  identity to inverse(reference) times layer. Inputs must be compatible
  local poses with unit rotations. Weight and mask values range from
  zero to one. An empty mask selects every node. Additive scale can
  reach zero, so check for singular transforms before shading.

For reusable authored graphs, pass a list of `animation.PoseOp` records to
`animation.pose_graph`. Supply a flat bank of compatible sampled poses and
an output row of exactly one skeleton. Slots start at zero, with one slot
per source row followed by one per operation. Each operation reads only
earlier slots. A reference slot selects additive blending. A mask index
selects one full row from the separate flat mask bank. Each parameter
index reads a caller-updated weight in [0,1]. The last operation produces
the output. Discard the output on error.

The evaluator processes one skeleton node at a time. The caller reuses
one scratch LocalPose per slot, independent of joint count. Use separate
input, scratch and output buffers. Sampling, heading selection, phase
and contact decisions remain with the application. The [moving deck
example](lock/trace.blood.in) passes the two directional neighbors and
one weight to a fixed graph for both rigs.

The test evaluates 121 timestamps including the loop boundary. It checks
the hinge axis and root position against analytic values at every step,
and checks zero Blood heap allocations after loading. At 1.5 seconds the
transition produces one unit of root travel and the child layer adds
22.5 degrees to the 90-degree hinge without changing root travel.

### Retargeting local motion

[retarget.blood](retarget.blood) maps a child-first GLB hinge onto a
separate parent-first rig with 1.5 and 0.75 unit links and a tip socket.
Run `examples/animation/run.sh`. It checks 91 timestamps, compares the
socket and a deformed vertex to an analytic arc and resolves the same
endpoint with a different IK pole. The loop checks zero heap allocations.

`animation.retarget` takes exact source rest and sampled local slices,
target rest locals, caller-defined links sorted by increasing target ID
and separate output storage. Supply rest poses explicitly. Time zero
may already contain animation. Map TRS slots only. The operation keeps
target scales and unmapped local transforms.

Each link rotates the source rest-relative quaternion into target joint
axes by conjugation, then applies that delta after the target rest rotation.
A separate parent-axis rotation converts translation deltas. Travel defaults
to zero to preserve bone lengths. Set a nonnegative ratio for root or
sliding motion. The application chooses correspondences, rest axes and
transition weights. No name matching or inferred proportions are used.

### Support-relative travel

`animation.travel_feedback(requested, actual, carry, normal)` takes
three displacement vectors in the same coordinates over the same time
interval and a nonzero plane normal. Exclude the support motion from
`requested` and include it in the resolved `actual`. The caller decides
how to measure `carry`. For a rotating platform use a finite point delta
at the capsule, since the center velocity alone misses rotation.

The returned `relative` is actual minus carry projected onto the plane.
`remaining` is the planar request minus relative travel, including any
lateral error. `progress` is the fraction along the request, clamped to
[0,1]. Backward movement or a projected request of at most 1e-6 units
gives zero. This allocation-free operation has no physics dependency.

The optional Linux [support application](support.blood.in) composes the
animation package with the locked Rapier backend. Supply Blood 0.0.25,
Cargo with the locked dependencies cached, and the two [pinned biped
files](../assets/README.md#animated-import-matrix) under `target/assets`.
Run `examples/animation/support.sh`. It uses Cargo offline and checks
both asset hashes. No files are downloaded by this command.

The application owns two separate worlds, each with a moving dynamic deck
under zero gravity and a fixed wall. It probes a walkable support with
`World.ground`, steps at 60 Hz, obtains `World.point_delta`, and supplies
separate root and support deltas to [`character.advance`](../../packages/physics/character/README.md).
The example adds the dynamic support delta once.
Rapier can apply kinematic friction automatically. Adding the same carry
again on a kinematic deck can move a capsule too far.

Both source clips are in place. The example authors a 1 m/s forward
track, adds the projected hip displacement below the file's static
coordinate transform, and compensates that component in the local pose.
The resolved fraction advances the clip clock, controls a smoothed
subtree blend to rest and selects marker intervals. Those choices belong
to the application. It samples an actual skin palette each tick and
checks movement, marker order and zero allocations for the animation
portion. Solver queries and setup can allocate.

Over 120 ticks each biped advanced about 0.99 m before the wall and
followed 0.50 m of lateral deck travel. Both measured 60 blocked ticks.
CesiumMan reached 0.996 s of clip time and RiggedFigure reached 0.992 s.
Only the 0.25 s marker fired. This checks native pose and physics data
without rendering, foot locking or automated gait matching.

### Directional blending and socket lock

See the [rendered two-rig contact test](lock/README.md) for a native
and browser example combining these functions with the character adapter.

* `animation.directional_pair(keys, heading)` selects two neighboring
  pose IDs and a linear weight around a circle. Supply strictly increasing
  keys in turns from zero inclusive to one exclusive. The heading wraps
  through negative values and across the last-to-first interval. Select
  idle independently, sample the chosen poses at compatible phases, and
  pass the weight to `animation.blend_locals`.
* `animation.plant(asset, chain, target, pole, mut pose, mut world, mut palette)`
  rotates a contiguous upper, lower and tip chain. Call `pose_skin`
  first. The goal is the origin of `chain.tip`, a socket on the end node.
  Supply absolute goal and pole in the same coordinate frame as world.
  The caller chooses the contact window, target and preferred bend.
  The solver uses `reach3d` and Bloodshot's two-bone IK, applies local
  rotation corrections, restores tip orientation and reevaluates the
  node transforms and inverse-bind palette. Translations stay unchanged.
* The parent basis must preserve angles and handedness. Upper and lower
  local scales must be positive and uniform. The three nodes must use TRS.
  Coincident targets and collinear poles can fail. Discard pose and scratch
  buffers on failure. Unreachable goals clamp without stretching. Inspect
  `ContactError.before` and `.after` for socket distance and
  `.length_error` for the larger absolute change in segment length.
  For several contacts, each solve sees the preceding solve's pose.

### Inspecting a graph and authoring events

![Pose inspector with two clip events](inspector/pose-inspector.png)

Run `examples/animation/inspector.sh --serve` and open
[the local view](http://127.0.0.1:8027/). Supply CesiumMan, RiggedFigure and Fox as
[hash-checked GLBs](../assets/rigs/samples.sha256) under `target/assets`,
Blood 0.0.25 and Python 3. Without `--serve`, the same script runs Blood
tests, native sampling and a Chromium control test via Python Playwright, Pillow 12.1+
and `/usr/bin/chromium`. The screenshot goes to `target/pose-inspector.png`.

The [example](inspector/app.blood.in) loads authored graphs. The default blends
a clip's first pose and the selected sample in local space, then draws
projected world-space links from the composed hierarchy. Set Weight to
zero to isolate slot 0 or one to isolate slot 1. Playback and event
placement use 61 equally spaced samples including both endpoints.

Select **Blend** or **Ease in** and compare at half weight. The
[blend graph](inspector/blend.json) mixes source slots 0 and 1 into
slot 2. [Ease in](inspector/ease.json) blends slots 0 and 2 again
into slot 3. This squares the translation weight. Rotations use the
existing quaternion blend at each operation.

**Load graph** reads local JSON with no upload. Start with either example.
The inspector accepts one to sixteen `PoseOp` entries in `ops`, up to
4,096 bytes total. Use parameter 0. Schema 1 requires a null mask.
A null reference selects blending. An earlier reference slot selects
an additive difference. Future slots and cycles are rejected. An invalid
file leaves the previous graph active. Custom selection lasts until reload.

For a local blend mask, choose a node and percentage, then **Set subtree**.
The first edit assigns row 0 to the last operation. **Inherit** removes
an override. The nearest explicit ancestor wins, with zero outside all
selected subtrees. A zero-weight joint can still move in world space
when a parent moves. **Save graph** exports the graph and its rules.
Try **Load graph** with [fox-mask.json](inspector/fox-mask.json) on Fox
Run. The forelegs blend at full strength, the tail at half strength
and the hind legs stay in their initial pose.

![Fox Run with nested local weight overrides](inspector/mask.png)

Schema 2 adds `rig` (0 CesiumMan, 1 RiggedFigure, 2 Fox) and up to 64
`rules` of the form `{"row":0,"node":15,"weight":0.5}`. These IDs refer
to the pinned fixtures. At least one operation must reference a mask.
Set operation mask indices in JSON to use up to four rows. The editor
shows the selected row, marking explicit overrides with an asterisk.
Run `examples/animation/inspector.sh --installed` to audit and test the
packaged SDK, including native and browser graph replay.

Applications can derive `std.Json` for their own documents containing
`Vec<animation.PoseOp>`. At import, call
`animation.pose_layout(ops,source_count)` and check the returned
`scratch`, `parameters` and `mask_rows` against application budgets.
Scratch counts LocalPose elements, independent of skeleton size. Each
mask row has one f32 per node. Check multiplication against capacity
before allocating the flat bank. Use `animation.compile_masks` to fill it
once per graph or rig change, then pass it to `animation.pose_graph`.
The compiler uses caller storage and rejects duplicate row/node pairs,
invalid topology and weights outside [0,1]. Discard the bank on error. The runtime evaluator also checks
indices, weights and mask values. The two-source and single-parameter
limits belong to this example.

Select a numeric ID and **Add at cursor**. Click an event to seek or
remove individual occurrences. **Export JSON** saves a sorted array
of `{time,id}` objects in clip seconds. Each clip retains its own list
of up to 64 events until reload. Export before leaving the page.
The cursor readout only shows events at that sample. Use `marker_span`
in the application to dispatch every crossing between updates.

For authoring in Blood, keep the count returned by `insert_marker` or
`remove_marker` and read only that prefix. The page uses sample indices
as marker times until export to keep equal sample times exact. IDs in
this view are unsigned 32-bit integers. The package accepts 64-bit IDs.

![Walk clip with separate authoring state](inspector/walk.png)

The page retains three source buffers and a copy of the current sampled
graph. It rebakes on graph, model or weight changes and frees temporary WASM
buffers in finally blocks. The app selects clip 0 for the two humanoids
and clip 0, 1 or 2 for Fox. The inspector accepts the 22 and 26 node
layouts. It fits the skeleton projection to the sampled motion bounds.

The [marker CLI](inspector/markers.py) checks the same JSON produced by
**Export JSON**. Validate the [Walk example](inspector/walk.json) with
`python3 examples/animation/inspector/markers.py examples/animation/inspector/walk.json --duration 0.7083333134651184`.
The duration is in seconds. Tied events preserve authoring order. The
test compares a real export to this sample and rejects extra or duplicate
fields, unsorted timestamps, invalid IDs and out-of-clip times.

In Chromium, changing weight from one to zero at sample 16 changed 11919,
8556, 32214, 31571 and 26314 pixels respectively for CesiumMan,
RiggedFigure, Survey, Walk and Run. The threshold is over 16 levels in
any RGB channel. This includes view fitting. The test compares the 61
samples to native output and asserts zero Blood heap allocations while
evaluating each bank after import. The repeated-switch check runs five
batches of 25 clip changes, requesting garbage collection before each
browser heap reading. The measurements cover the page and WASM linear
memory. They exclude GPU and whole-process memory.
In this run, WASM capacity held at 2,031,616 bytes. JavaScript used heap
rose from 2,291,260 to 2,295,136 bytes over five
readings. Backing storage held at 684,967 bytes.

Motion © 2017 Cesium, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The humanoid skeleton projection adapts the [two original sources](lock/README.md#attribution).
[Fox](../assets/README.md) adapts PixelMannen's CC0 model, tomkranis's
rig and motion and AsoboStudio and scurest's glTF conversion (CC BY 4.0).

For the same graph with split glTF inputs, open
[the external buffer example](http://127.0.0.1:8027/?external) while
serving the inspector. The host selects three fixed JSON and BIN pairs
from the temporary local site. It does not fetch arbitrary document URIs.

## Cross-rig masks and rest-frame transfer

![Knight at rest, with all mapped rotations and with only arm rotations](inspector/correspondence.png)

Supply the three local inspector assets above and the pinned
[CC0 Knight by Kay Lousberg](playback/README.md) at `target/Knight.glb`.
Run `examples/animation/inspector.sh --mapping` with NumPy and the inspector
dependencies. It installs and audits the SDK, runs native and Chromium
WASM comparisons and writes `target/correspondence.png`. For scrubbing and
**Export resolved map**, use `--serve-mapping` and visit
`http://127.0.0.1:8027/mapping.html`. This is a skeleton projection.
Motion adapted from [CesiumMan](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/CesiumMan),
© 2017 Cesium, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

[humanoid.json](inspector/humanoid.json) is an application-owned schema 1
example. Each entry is an exact source name, target name and boolean
translation opt-in. The source and target fields pin SHA-256 digests.
The orientation is a source-to-target model quaternion in xyzw order.
Units specify target model units per source unit. The sample keeps
translations at target rest and uses the identity model rotation.

```sh
python3 examples/animation/inspector/correspondence.py \
  examples/animation/inspector/humanoid.json target/assets/CesiumMan.glb \
  target/Knight.glb > map.json
```

The offline resolver rejects unknown versions, changed assets, duplicate
keys, absent or ambiguous names, repeated mappings and invalid units or
axes. It prints unmatched nodes to stderr. The resolved schema 1 map
replaces names with sorted numeric pairs and weights with source mask
rules. The browser checks both digests. Applications must enforce asset
identity before passing numeric IDs to Blood. No names are guessed.
A valid pair can still be anatomically wrong, so inspect the poses.

1. Call `animation.audit_bones` with a count array per rig, sized to its
   node count. It returns the number of invalid pairs. Inspect zero
   counts for gaps and counts above one for conflicts. Both preparation
   functions require increasing target IDs and unique source IDs.
2. Call `animation.bind_bones` once with one output link per pair. It
   converts joint and parent frames from the asset rest transforms.
   Travel accounts for uniform ancestor scale. Mapped nodes must be TRS.
   Static matrix ancestors must reconstruct as proper rotations with
   positive uniform scale within 0.0001 normalized column error. Shear,
   reflections, nonuniform scale and cycles on mapped paths fail.
3. Compile masks on the source with `animation.compile_masks`, then call
   `animation.remap_masks` with the row count and separate exact-sized
   banks. Each row has one weight per node of its rig. Unmatched targets
   receive zero local influence. Transferring compiled weights avoids
   accidentally including new branches in the target hierarchy.
4. Pass the actual rest locals and sampled source pose to
   `animation.retarget`, then blend with `animation.blend_locals` and
   compose with `animation.pose_skin`. The example checks zero heap
   allocations after loading and decoding. Preparation includes quadratic
   duplicate checking and belongs outside the sampling loop.

The 22-node source maps 18 nodes to the 57-node target. The two upper-arm
rules select six destination nodes. Across 61 samples the masked legs
stayed exactly at rest and both hands traversed over 0.65 model units
in depth. The unmapped wrists retain their local transforms and move with
their parents. Native and Chromium WASM agreed exactly on this run
(test tolerance 1e-5). This local-delta transfer omits motion from skipped
ancestors and does not solve for end-effector placement or ground contact.

### Rotations across skipped joints

![Local transfer, model-space rotation projection and four optional IK targets](inspector/chains.png)

Run the same `--mapping` test or open `/mapping.html?chains` with
`--serve-mapping`. Credits and local inputs are the same as above.
The example deliberately removes the four upper-arm and thigh links
from the 18-link reference. It measures both hands and both feet across
61 CesiumMan samples on the 57-node Knight.

| Mean position error in target model units | 14 local links | Projected rotations | Projection and IK |
| --- | ---: | ---: | ---: |
| Hands | 0.47445 | 0.19500 | 1.14e-7 |
| Feet | 0.18307 | 0.11905 | 7.72e-8 |

The last column uses reachable positions and elbow/knee poles from the
full map. This is a controlled recovery test. Applications must supply
their own goals and poles. Positions can remain wrong after projection
because an omitted joint still changes the lever arm. In this run the
largest projected hand or foot basis discrepancy was 1.39e-6, measured
as the maximum Euclidean distance between corresponding X or Y columns.
IK may change intermediate joint orientations.

* Call `pose_skin` on the sampled source, then `retarget` as above. Pass
  its output to `animation.project_rotations` with source model transforms,
  the target asset, the same links and model orientation used at bind,
  and one reusable `ProjectionSlot` per target node. Use complete source
  node transforms, separate from the inverse-bind palette.
* Each desired model rotation is the aligned source rotation multiplied
  by the inverse bind-axis conversion. The solver removes the current
  target parent's rotation in hierarchy order. Unmapped local rotations,
  translations and scales stay unchanged. Twist accumulates at the next
  mapped joint. There is no twist distribution or joint-limit solver.
  Supply positive uniform scales and rigid axes throughout the target
  and at sampled source links. Static matrix targets may only be ancestors
  or unmatched nodes. Projection does not recover skipped translation.
* Optionally call `pose_skin` again and use `animation.plant` with explicit
  model-space targets on selected contiguous two-link chains. Inspect
  `ContactError.after` for residual reach error. The example uses wrist
  offsets for hands, interpolates goals by caller strength and skips IK
  at zero. Do this before any final masking that should override IK.
* Keep a single application timeline. The test checks two marker crossings
  exactly once, unchanged hip positions across modes, and all 57 rest
  transforms within 1e-5. A separate changed-hierarchy test exercises
  moving root translation at 2× unit conversion and simultaneous parent
  and intermediate rotations.

The runner compares all three panels between native Blood and Chromium
WASM with tolerance 1e-5. Projection cost is estimated from the median of
nine paired timings with one and 128 projections per sample, divided by
the 127 extra calls and 61 samples. This measures repeated warm projection
on a single rig, excluding most decode, IK and rendering cost.
On this Linux run the estimates were 2.19 µs native and 4.71 µs in
Chromium WASM, with zero observed output difference. The sample loop
checks that heap allocation counts remain unchanged.

### Twist sharing and joint limits

![Indexed Knight arm with an added 1.4 radian roll, shared roll and limited roll](inspector/twist.png)

Use the same assets and `--mapping` test above. To scrub the deformed
mesh, open `/mapping.html?twist` with `--serve-mapping`. The original
CesiumMan clip is selected initially. The capture explicitly adds 1.4
radians of roll to the retargeted forearm to make the difference easier
to see. Blood skins the 486 vertices of KayKit Knight's left arm. The
browser draws its 594 indexed triangles with flat shading in Canvas.
Motion adapted from CesiumMan © 2017 Cesium, CC BY 4.0. Knight by Kay
Lousberg, CC0. Source links and pinned inputs are listed above.

Use `animation.swing_twist(rest,current,axis)` on unit local quaternions.
The unit axis is expressed in the joint's rest frame. The decomposition
is `inverse(rest) * current = swing * twist`. Twist is signed in radians
on the shortest arc. Equivalent quaternion signs give the same choice
at a half turn. If the squared norm of the quaternion's scalar and
axial projection is at most 1e-12, twist is ambiguous. The result flags
`singular`, reports zero twist and retains the rotation as swing. The
stateless result can jump across the ±π branch cut. Callers handling
continuous revolutions should track unwrapped phase separately.

* `animation.limit_joint` accepts a circular swing cone in [0,π] and a
  signed twist interval inside [−π,π] containing zero. Use the original
  rest rotation even after retargeting. This keeps rest admissible.
* `animation.spread_twist` takes contiguous parent-to-child `TwistShare`
  entries. Nonnegative weights must sum to one within 1e-5. Start from
  a freshly sampled pose each frame. The first joint drives the roll.
  The axis follows each original child rotation, preserving existing
  bends and the chain's final orientation. Supply positive uniform
  scales. Static matrix links are rejected. A bent chain can shift
  the tip and any children attached to an intermediate node.
* The example uses local +Y, sharing 25% to forearm, 50% to wrist and
  25% to hand. The last panel limits the driver to 0.15 radians of
  swing and ±0.10 radians of twist before sharing. Applications may
  clamp each individual joint after sharing instead. This can sacrifice
  endpoint orientation. Recheck limits and reach after any IK pass.

Maximum changes against the same retargeted input over 61 samples are
in model units, except basis error which measures the larger Euclidean
difference between corresponding hand X and Y columns.

| Input and operation | Hand position | Hand basis | Vertex displacement |
| --- | ---: | ---: | ---: |
| Original, shared | 0.000214 | 2.26e-7 | 0.02514 |
| Original, limited then shared | 0.06752 | 0.21777 | 0.10863 |
| Added roll, shared | 0.00158 | 4.51e-7 | 0.17609 |
| Added roll, limited then shared | 0.06424 | 1.37836 | 0.24311 |

The test compares all vertices, indices, driver angles and hand samples
across native Blood and Chromium WASM with tolerance 1e-5. The hot loop
checks unchanged heap allocation counts. Nine paired runs with one and
256 iterations estimate the incremental cost of one three-node spread,
three rotation resets and one driver clamp per sample. This differential
measurement excludes most loading, skinning and drawing work.
On this Linux run the median estimates were 0.46 µs native and 0.60 µs
in Chromium WASM. Both inputs matched exactly across the two builds.

### Tracking roll through multiple turns

![The same arm after crossing the signed angle boundary](inspector/turns.png)

In the twist inspector select **Turns, reversal and seek**. The added
driver roll advances 0.8 radians per sample to 14.4 radians, reverses
to −12 radians, and seeks to zero at sample 52. The comparison uses the
same CesiumMan motion and KayKit mesh credited above.

Call `animation.spread_tracked` on a fresh pose with the same chain and
axis as `spread_twist`. Pass `.None` on the first sample, then pass
`.Some(previous)` with the returned `TwistPhase`. Store one result per
chain. On a discontinuous seek, changed axis or new rig, reset with
`.None` or supply a known phase near the destination. To reproduce
prior winding after scrubbing, restore a checkpoint and replay in order.

The algorithm selects the equivalent angle nearest the previous phase
in f64, reducing each weighted rotation before converting to f32. The
absolute phase budget is 10 million radians. Sample strictly below π
radians of twist travel per step. Greater motion aliases and exact
half turns are ambiguous. At singular samples it holds the previous
phase (initially zero), absorbs the remainder into swing and flags
`singular`. Resume only if the phase is still known within a half turn.
This preserves orientation, without guaranteeing that a heavily twisted
linear skin will retain volume.

The installed test measured maximum phase error 1.02e-6 radians against
the authored roll plus clip twist. Before the explicit seek, peak
forearm steps dropped from 1.387 to 0.209 radians and peak vertex
travel from 0.22668 to 0.19443 model units. The reset agreed with fresh
stateless sharing. Repeated native runs matched exactly, as did Chromium
WASM. Median incremental cost per tracked spread including three rotation
resets was 0.29 µs native and 0.42 µs browser using the paired timing
method above. No heap allocations were observed in the sample loop.
