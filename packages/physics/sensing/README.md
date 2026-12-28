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

Call `scan_moving` with 1–256 distinct live Target bodies at their **start**
poses. Give the probe and every target a world-space displacement over
the same interval. Include stationary bodies explicitly with a zero delta.
Only listed bodies participate. Apply the motions separately after scanning.
For example, a stationary probe with a ball approaching from 3 m away at
10 m per tick and a combined radius of 0.5 m reports fraction 0.25 and
probe distance zero.

The classifier receives a Crossing. Its hit point includes target travel
up to the contact fraction. Its distance measures probe travel. For relative
travel at most 1e-8 m the helper uses an overlap query. Those records set
overlap_only, have fraction zero and supply zero vectors for point and
normal. Avoid using a sweep's initial penetration as a precise surface
witness. Results retain the earliest accepted crossing per key, ordered by
fraction, then target list order, then collider order. Earlier successful
calls still take precedence. Duplicate or stale targets fail the active
scan atomically. As with scan, inactive ticks skip validation.

Use this for small candidate lists. Each target incurs one world query
with the relative translation and the supplied filter. The helper does
linear insertion into the bounded pending list. Probe, target and relative
displacement components must each stay within ±1e6 m. Rotating geometry,
accelerating motion and unknown intervening solver trajectories require
separate handling. The helper assumes fixed orientations and straight paths.

## Verification

Run `examples/physics/sensing/verify.sh --web` from the repository root
with Blood, Rust, Playwright and Chromium available. Serve the printed
directory over HTTP to try the controls. The test checks native crossing
order and contact points against geometry and compares all 676 start,
duration and classifier combinations with Chromium within 1e-5.
