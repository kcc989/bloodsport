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

Capacity is 1 through 4096 distinct keys. Lookup scans the retained and
pending keys linearly per hit, suitable for small windows. Capacity bounds
retention only. Query failure and capacity overflow fail the entire call
without recording any new keys. Keep prior observations and handle failure
explicitly. A larger gate requires replay to recover its earlier keys.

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

The classifier receives a Crossing with a zero-based target_index. Its hit point includes target travel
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
probes. The gate checks keys linearly, which can dominate dense results.

Probe, target and relative
displacement components must each stay within ±1e6 m. Rotating geometry,
accelerating motion and unknown intervening solver trajectories require
separate handling. The helper assumes fixed orientations and straight paths.

## Verification

Run `examples/physics/sensing/verify.sh --web` from the repository root
with Blood, Rust, Playwright and Chromium available. Serve the printed
directory over HTTP to try the controls. The test checks native crossing
order and contact points against geometry and compares all 676 start,
duration and classifier combinations with Chromium within 1e-5.

### Moving field profile

The same command benchmarks [field_scan](../../../examples/physics/sensing/profile.blood)
on prebuilt worlds. Each host call extracts collider poses, builds target
motions, opens a gate, scans and writes ordered indices, times and points.
The host checks the output after timing. One in eight spheres intersects.
Another eighth passes the bounds test at a corner but misses geometrically.
The remaining spheres are distant. An independent relative-motion formula
checks every returned index and witness, including a grouped-key pass.

Measured on a shared Xeon Platinum 8573C with Chromium 156 and native
Linux. Values are milliseconds per scan, median / p95 across 31 samples
after six warmups. Samples average multiple calls for timer resolution.

| Targets | Contacts | Calls per sample | Native | Chromium |
|---:|---:|---:|---:|---:|
| 50 | 7 | 32 | 0.010 / 0.018 | 0.028 / 0.050 |
| 500 | 63 | 4 | 0.133 / 0.154 | 0.275 / 0.375 |
| 4096 | 512 | 1 | 1.612 / 2.207 | 1.900 / 2.300 |

These figures exclude world creation, stepping and rendering. The fixture
uses one collider per body. More children or a higher hit rate increase cost.
