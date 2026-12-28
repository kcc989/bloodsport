# BPSC 2–5 scene graphs

Use `SceneGraph` for authored mechanisms and terrain. Keep
[Scene](SCENE.md) for compact version 1 primitive scenes. Both encoders
and decoders are pure Blood. Scene accepts version 1. SceneGraph accepts versions 2–5.
Choose by the little-endian word at byte 4 after checking length and magic.
These files describe a fresh world and omit backend checkpoints. Compatible engines may still simulate the same scene differently.

## Build, inspect and simulate

1. Assign strictly increasing nonzero keys separately to GraphBody and
   GraphJoint records. Supply each body's Description, initial quaternion
   and solver groups. Reference body keys from each joint. Graphs may cycle.
2. Call `graph.encode()` and store the returned bytes in the application.
   Call `physics.SceneGraph.decode(data)` to inspect the same typed arrays
   before allocating a world. Invalid inputs return None.
3. Call `graph.instantiate()` with the Solver capability. This creates a
   configured world with one primary collider per body, zero velocities
   and the requested joints. Failure closes any partial world. Convex
   hull construction can still fail on coplanar or degenerate input.
4. Map keys to live handles with `body_at(i)` and `joint_at(i)` immediately.
   Indices follow the two arrays independently. Removing objects can change
   ordinals. Keep the original graph for editing and future recreation.

[rig.blood](../../examples/physics/rig.blood) shows a compound fixed frame,
a hinged arm and a sliding carriage. Run `examples/physics/verify.sh --web`
and serve the output as described in the package README. The browser loads
the native writer's mechanism.bpsc, inspects the limit, runs the configured
motors and reverses them at frames 45 and 135. Change the hinge limit,
scrub the results and use **Save mechanism** or **Open mechanism**.
The viewer accepts its own three-body preset layout with a symmetric limit
of 0.2–0.7 rad. This preserves the wireframe layout and calibration checks.
Use **Live sandbox** to open a different graph, step it and apply impulses
or motor changes. The SDK accepts the full graph format below. Run
`python3 examples/physics/scenes.py /tmp/physics-scenes` to generate
standalone terrain and double-pendulum files. The independent writer shows
how to attach a massless sensor to the fixed pivot.

## Canonical representation

Integers are little-endian u32 and floats are little-endian IEEE binary32.
A vector is XYZ and a quaternion is XYZW. Distances use meters, angles use
radians and time uses seconds. Store fields in the listed order without
padding or trailing bytes. Each shape and joint tag selects exactly one
payload. Writers reject unsorted and duplicate keys. Vertex, triangle and
part order and finite float bit patterns, including signed zero, are part
of the authored data. No sorting, quaternion sign changes or geometry
simplification occur in the codec. Equivalent physical arrangements can
have different authored data.

All floats must be finite and have magnitude at most 1,000,000. Quaternion
squared length must be within 0.0001 of one. Dimensions are in [0.001,10000].
Limit files to 5 MiB, with at most 1,048,576 words total for shapes including
tags. Apply your own workload limits before instantiation. A structurally
valid scene can still be expensive or physically unstable. There is no
checksum or authentication.

| Header offset | Value |
| ---: | --- |
| 0 | ASCII BPSC |
| 4 | First applicable version in order of precedence — 5 for baked bodies, 4 for radial joints, 3 for contact rules, otherwise 2 |
| 8 | Body count, 0–4096 |
| 12 | Gravity vector |
| 24 | Joint count, 0–4096 |
| 28 | Solver iterations, 1–64 |
| 32 | PGS iterations, 1–32 |
| 36 | Stabilization iterations, 0–32 |
| 40 | Extra friction iterations, 0–32 |
| 44 | Maximum CCD substeps, 1–32 |

Bodies follow the 48-byte header. Each has a 68-byte prefix and one shape.

| Body offset | Value |
| ---: | --- |
| 0 | Body key |
| 4 | Motion, 0 fixed, 1 dynamic, 2 velocity kinematic, 3 position kinematic |
| 8 | Flags, bit 0 sensor, bit 1 CCD, bit 2 explicit kilograms, bit 3 child list, bit 4 bake inertia (v5 only). Other bits zero |
| 12, 16 | Collision membership and mask |
| 20, 24 | Solver membership and mask |
| 28, 32 | Friction [0,100] and restitution [0,1], both floats |
| 36 | Mass in kg or density in kg/m³, float in [0.000001,1000000] |
| 40, 52 | World position vector and rotation quaternion |

| Shape tag | Payload following tag |
| ---: | --- |
| 0 | Ball radius |
| 1 | Box half extents vector |
| 2 | Capsule radius and Y half segment |
| 3 | Convex point count (4–4096), then local vectors |
| 4 | Fixed mesh vertex count (3–65536), triangle count (1–65536), vertices then zero-based index triples. Squared cross product must be at least 1e-16 |
| 5 | Fixed heightfield row count, column count (both at least 2), scale vector, then row-major float samples (at most 262144). Rows span Z, columns span X |
| 6 | Compound part count (1–1024), then local parts |

Each part starts with its own tag and a local center vector. Tag 0 adds a
ball radius, 1 adds box half extents, 2 adds box half extents and rotation,
and 3 adds capsule radius, half segment and rotation. Parts share material
and filters. For independent child sensors, materials and groups use GraphBody.children.

### Optional child list

When body flag bit 3 is set, append a positive u32 child count **after**
the primary shape, followed by that many child records. Otherwise omit
both count and records. Graphs without children retain their original BPSC
2 bytes. Early BPSC 2 readers reject the new flag. The total child count
across the graph is at most 4096. Keys are nonzero and strictly increasing
within each parent. On initial creation, collider index 0 is the primary,
and index i + 1 corresponds to child i. Keep live handles after lookup.

| Child offset | Value |
| ---: | --- |
| 0 | Child key |
| 4 | Flags, bit 0 sensor and bit 2 explicit kilograms. Other bits zero |
| 8, 12 | Collision membership and mask |
| 16, 20 | Solver membership and mask |
| 24, 28 | Friction and restitution |
| 32 | Density or kilograms. Density may also be zero |
| 36, 48 | Local offset vector and rotation quaternion |
| 64 | Shape tag followed by shape payload |

Children use the same shape limits and material rules as primary colliders,
including fixed-only terrain. Their shapes count toward the graph's shape
budget. There is no nesting. Shared runtime resources must be expanded to
their authored shape before encoding.

After all bodies write each joint key, first and second body keys, joint tag
and two local anchor vectors. Endpoints must exist and differ, and at least
one must be dynamic. Fixed (0) and spherical (1) records end here. Hinge
(2) and slider (3) records continue with the following fields.

1. Local axis vector of length greater than 1e-8 and contacts flag (0 or 1).
2. Limit flag. Zero omits limits. One adds minimum and maximum floats in
   ascending order, allowing equality.
3. Motor tag. Zero disables the drive. One adds speed, gain and maximum.
   Two adds target, stiffness, damping and maximum. Gain, stiffness and
   maximum must be positive. Damping must be nonnegative. Hinge limits
   and position targets must lie in [−π,π].

The native [verification script](../../examples/physics/graph_test.py)
uses an [independent Python writer](../../examples/physics/scenes.py) for a mesh and a heightfield with
two falling bodies. The browser and native readers re-encode those bytes
and verify the resulting contacts. The separate mechanism test compares
all single-bit mutation verdicts between the two targets.

## Version 3 contact rules

For graphs without radial joints or baked bodies, an empty `contacts` array selects version
2 and declared `GraphContact` entries select version 3.
Version 2 readers reject this version. Body and joint encodings are
unchanged. After the last joint, append a u32 count (1–4096) and exactly
that many 36-byte records.

| Offset | Field |
| ---: | --- |
| 0, 4 | first and second body keys, first strictly smaller |
| 8, 12 | left and right child keys on those bodies, zero for primary |
| 16, 20 | friction [0,100] and restitution [0,1], floats |
| 24 | first surface velocity relative to second, world XYZ in m/s |

Order records strictly by (first, second, left, right). Both endpoints
must exist and be solid. Negate the velocity when reversing the authored
pair to meet the ordering requirement. Instantiation installs rules after
all joints and fails if a rule cannot be installed. Consumers lacking
support for this response should reject version 3. Actual response
depends on masks, contact geometry and solver implementation.

The format describes initial configuration. Updating a running world's
rules leaves the source graph unchanged. Edit the graph to persist a new
policy. Axis locks and dynamic state remain outside the graph. See
[the consumer](../../examples/physics/stress.blood) for a conveyor example.

## Version 4 spring and rope links

Version 4 requires at least one radial joint. Header, body, child and
existing joint records retain their layouts. After the common joint
key, endpoint keys, tag and two anchor vectors, append the following.

| Tag | Link | Payload after anchors |
| ---: | --- | --- |
| 4 | Spring | contacts u32, rest length, stiffness, damping, maximum force |
| 5 | Rope | contacts u32, maximum length |

Contacts must be 0 or 1. The remaining fields are f32. Lengths (m),
stiffness (N/m) and force (N) must lie in [1e-6, 1e6]. Damping (N·s/m)
must lie in [0, 1e6]. A spring requires a dynamic second endpoint.
A rope requires at least one dynamic endpoint. After all joint records
write the version 3 contact count and records, allowing **zero** records
in version 4. The count word is always present.

Writers select the lowest applicable version. Readers reject radial tags
under versions 2 and 3, version 3 with zero rules, version 4 without a
radial joint, unknown versions and trailing bytes. Existing version 2
and 3 files need no migration. Older readers reject version 4. To target
an older reader the application must explicitly remove or replace all
radial links before encoding. This changes the mechanism. Source clients
matching `Link` exhaustively must handle `.Spring { joint }` and
`.Rope { joint }`.

### Save live configuration for a fresh run

Keep application keys, shape descriptions, mass policies and initial poses.
Update the graph when replacing geometry or editing a material. Effective
kilograms alone cannot recover the original density policy. For example,
after retuning an existing link with unchanged endpoints, update the
corresponding graph record before calling encode.

```blood
graph.joints[0].link = world.joint_info(spring).get()?.link
graph.joints[1].link = world.joint_info(rope).get()?.link
let bytes = graph.encode().get()?
```

The [writer](../../examples/physics/radial.blood) edits a box, sets its
mass to 2 kg, retunes both links and preserves a contact rule. Open
`radial.bpsc` from the verification output in the live sandbox to inspect
the 2.5 m spring rest length and 2.55 m rope limit. The
[reader](../../examples/physics/radial.py) compares native and Chromium
bytes, malformed inputs and fresh simulations against an independently
constructed graph.

In this fixture the first 120 ticks at 120 Hz matched the authored start.
A third world seeded at tick 120 with only the load pose and velocities
differed by up to 0.00000685 m (sum of absolute XYZ errors) over the next
120 ticks. That comparison includes pose transfer and lost solver state.
It does not isolate a single cause or bound drift for other scenes.
For continuation use the exact checkpoint or compatible disk save.
Portable graphs omit velocities, cached impulses, sleeping state, pending
targets and realized inertia tensors. Version 5 can declare a mass recipe.

## Version 5 authored mass recipes

Set `GraphBody.bake_inertia` to true to use the authored geometry and
materials as a recipe. The default is false. The record stores this
choice in body flags bit 4 (mask 16). At least one body must select
baking for version 5. Joint records may include any version 4 tag.
Always emit the contact count, including zero. Earlier versions reject
the flag. Version 5 rejects a missing bake declaration, unknown flags,
baking on nondynamic bodies and more than 4095 children on a baked body.
Graphs without baking keep their previous encoding.

```blood
graph.bodies[1].bake_inertia = true
let authored = graph.encode().get()?
let world = physics.SceneGraph.decode(authored).get()?.instantiate().get()?
```

Instantiation attaches the primary and ordered children, then calls
`bake_inertia` once before attaching joints. Failure, including a rejected
numerical conditioning check, closes the partial world and returns None.
Successful baking moves the total into the extra mass slot. The live
colliders contribute zero. Keep the source graph, including fixed kg,
density, child poses, sensor masses and geometry, for later editing.

After a geometry change, update the matching authored shape and settings.
Bind new entries to the live colliders and explicitly call `rebake_inertia`
with the desired velocity policy. Graph instantiation always starts at
zero velocity. Neither the policy nor any solver state is serialized.
If live geometry changed while inertia stayed frozen, the new geometry
alone cannot reproduce that old tensor. Manual ballast and arbitrary
extra inertia are also outside this format. Use an exact save for those
states. Clearing the flag to target an older reader can change the
physical response of offset colliders.

[The independent consumer](../../examples/physics/recipe.blood) matches
all Link variants. It applies a torque impulse to a 1 kg cube and rotated
2 kg child connected to spring and rope constraints. It compares a live
resize and rebake against a graph authored at the final size. The
[host checks](../../examples/physics/recipe.py) verify mass, center,
angular response, 180 steps of motion and identical native/browser bytes.

Run `examples/physics/recipe_kit.sh --web` from a committed checkout to
pack, install and audit just the physics selection, compile its Rapier
host from source, and run the external Blood consumer on Linux and
Chromium. The script requires the same toolchains as the main verification
script and uses a temporary workspace. Omit `--web` for native only.
