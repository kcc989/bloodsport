# Swept observations

Use this optional package when a moving probe should report each chosen
identity once during an application-defined interval. The [scanner
example](../../../examples/physics/sensing/main.blood) moves a ball through
four thin sensor planes in both directions. Change the classifier to see
each plane, each supporting frame or only crossings on the return stroke.

```blood
priv fn owner(skip:physics.Body,h:physics.SweepHit) -> Option<physics.Body> {
    if h.body==skip { .None } else { .Some(h.body) }
}

// Inside a function with physics.Solver, std.NotFound and sensing.ScanError
let gate = sensing.open<physics.Body>(w,span,64).get()?
let hits = sensing.scan(mut gate,tick,shape,start,delta,filter,self_body,owner)?
```

Keep the gate across calls in the same world. Create a fresh gate for each
new bs_action.Window and after restoring or replacing a world. The window
includes its start and excludes its end. Inactive ticks return empty
without querying. Submit segments in time order. The entire nonzero
translation belongs to the supplied tick. Split paths at turns and timing
boundaries. Each World.sweep sees current colliders at rest and a fixed
query orientation. It cannot reconstruct movement between solver steps.

The physics filter applies first. The classifier reads owned results after
the solver returns. None ignores a hit. Some retains the first occurrence
of that key across calls, including repeated scans in one tick. Within a
scan the order is distance, body, collider. Use generation-aware handles
to distinguish replacements or application keys to group colliders.
Removal leaves earlier keys in the gate. The caller owns all reactions.

Capacity is 1 through 4096 distinct keys. The default open scans the retained and
pending keys linearly per hit, suitable for small windows. Capacity bounds
retention only. Query failure and capacity overflow fail the entire call
without recording any new keys. Keep prior observations and handle failure
explicitly. A larger gate requires replay to recover its earlier keys.

### Indexed gates

Use `open_indexed` for large contact sets. Both scan functions share its
keys. Keep the same gate across ticks. Give the constructor a stable
function from key to u32. Equal keys must hash to the same number.
For dense u32 application IDs an identity function is sufficient.

```blood
priv fn bucket(k:u32) -> u32 { k }
let gate = sensing.open_indexed<u32>(w,span,4096,bucket).get()?
```

The gate keeps two u32 slots per permitted key (32 KiB at 4096).
Hash modulo slot count selects the first slot and linear probing resolves
collisions by equality. Hashes never decide which observation wins.
A well-distributed hash gives expected constant-time membership. A
constant hash preserves correctness but lookup can cost one comparison
per existing key. Overflow rolls back the new slots without losing
previously recorded keys. The [lifecycle fixture](../../../examples/physics/sensing/lifecycle.blood)
forces all keys into one bucket and retries after overflow and removal.

## Moving targets

Choose **Moving frames** in the scanner to translate the two frames at
different speeds. The colored lines show the start of a tick and the gray
lines show its end. The accepted point lies on the moving plane at impact.

Call `scan_moving` with 1–4096 distinct live Target bodies at their **start**
poses. Give the probe and every target a world-space displacement over
the same interval. Include stationary bodies explicitly with a zero delta.
Only listed bodies participate. Apply the motions separately after scanning.
For example, a stationary probe with a ball approaching from 3 m away at
10 m per tick and a combined radius of 0.5 m reports fraction 0.25 and
probe distance zero.

The classifier receives a Crossing with a zero-based target_index.
Inspect `c.hit.status` before accepting a key. For example, return None
for OutOfIterations or Failed to let a later converged hit win. An
overlap_only result always reports InitialOverlap.

For a nonzero relative sweep, the hit point includes target travel
up to the contact fraction. Its distance measures probe travel. For relative
travel at most 1e-8 m the helper uses an overlap query. Those records set
overlap_only, have fraction zero and supply zero vectors for point and
normal. Avoid using a sweep's initial penetration as a precise surface
witness. Results retain the earliest accepted crossing per key, ordered by
fraction, then target list order, then collider order. Earlier successful
calls still take precedence. Duplicate or stale targets fail the active
scan atomically. As with scan, inactive ticks skip validation.

The underlying World.sweep_moving accepts physics.Translation rows and
returns all MovingHit records in contact order without deduplication.
The backend stages one scalar call per target, builds the probe once and
checks each listed child against the probe's swept bounds in its parent's
frame. With fixed orientations, each coordinate varies linearly, so the
endpoint bounds enclose all intermediate poses. A small floating-point pad
retains boundary candidates. Only Rapier shape tests can produce hits.
The solver orders by impact fraction directly, including for stationary
probes. Use an indexed gate to reduce lookup time in dense results.

Probe, target and relative
displacement components must each stay within ±1e6 m. Rotating geometry,
accelerating motion and unknown intervening solver trajectories require
separate handling. The helper assumes fixed orientations and straight paths.

### Split at impact

`sensing.split_translation(start,delta,crossing.fraction)` returns the
interpolated position, displacement already traveled and remaining
displacement. Pass the same fraction for the probe and each target.
The resulting position describes the supplied reference point. The
separate hit.point is the surface witness. Inputs require a fraction
in [0,1] and start, displacement and end components within ±1e6 m.
Results use f32 arithmetic. This helper neither steps the world nor
resolves collisions. If a response changes either path, query the
remaining interval again. Initial overlap can yield zero progress.

## Verification

Run `examples/physics/sensing/verify.sh --web` from the repository root
with Blood, Rust, Playwright and Chromium available. Serve the printed
directory over HTTP to try the controls. The test checks native crossing
order and contact points against geometry and compares all 676 start,
duration and classifier combinations with Chromium within 1e-5.

### Moving field profile

The same command benchmarks [field_scan](../../../examples/physics/sensing/profile.blood)
on prebuilt worlds. Each host call extracts collider poses, builds target
motions, opens a gate, scans and writes ordered indices, times, points and
remaining displacements. The host checks output after timing. Sparse fields
have one crossing and one geometric near miss per eight spheres. Dense
fields make every sphere cross. Parallel fields begin fully overlapping
and stay that way, so every impact time is zero. Python orders exact
rational times and indices, then checks witnesses and remaining distance
with f32 tolerances. Grouping by index divided by 32 checks earliest hits.

Measured on a shared Xeon Platinum 8573C with Chromium 156 and native
Linux. Values are milliseconds per scan, median / p95 across 31 samples
after six warmups. Samples average 32, 4 or 1 calls for 50, 500 or 4096
targets respectively. Linear and indexed rows use the same fixture.

| Field | Gate | Targets | Native | Chromium |
|---|---|---:|---:|---:|
| Sparse | Indexed | 50 | 0.009 / 0.010 | 0.016 / 0.044 |
| Sparse | Indexed | 500 | 0.124 / 0.133 | 0.225 / 0.325 |
| Sparse | Indexed | 4096 | 1.486 / 1.626 | 2.000 / 2.500 |
| Dense | Linear | 50 | 0.017 / 0.018 | 0.022 / 0.034 |
| Dense | Linear | 500 | 0.254 / 0.284 | 0.325 / 0.400 |
| Dense | Linear | 4096 | 4.851 / 5.260 | 5.800 / 7.000 |
| Dense | Indexed | 50 | 0.017 / 0.022 | 0.022 / 0.025 |
| Dense | Indexed | 500 | 0.223 / 0.286 | 0.275 / 0.325 |
| Dense | Indexed | 4096 | 2.334 / 2.655 | 2.800 / 3.200 |
| Parallel | Indexed | 50 | 0.015 / 0.024 | 0.019 / 0.025 |
| Parallel | Indexed | 500 | 0.175 / 0.241 | 0.200 / 0.275 |
| Parallel | Indexed | 4096 | 1.831 / 2.128 | 2.200 / 2.700 |

These figures exclude world creation, stepping and rendering. Each body
has one collider. More children or a poor hash distribution increase cost.
