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

Run `examples/physics/sensing/verify.sh --web` from the repository root
with Blood, Rust, Playwright and Chromium available. Serve the printed
directory over HTTP to try the controls. The test checks native crossing
order and contact points against geometry and compares all 507 start,
duration and classifier combinations with Chromium within 1e-5.
