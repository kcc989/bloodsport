# Input

[Negotiate event tags and check recording compatibility](COMPATIBILITY.md).

Add `Dep { name: "input" }` to a Blood package. No host capability is required.
Keep one set of mutable state per source. Feed each event once, including
lifecycle changes. Preserve insertion order when nanosecond timestamps tie.

## From events to one application tick

Key events carry the place of the key. [keys.blood](keys.blood) names the codes,
such as `input.KEY_SPACE`.

1. Drain the host into caller-owned storage. Use `queue`, `enqueue` and
   `pop_due` for a clock domain. On `Full`, retain the rejected event and
   retry after draining. For a live source, `enqueue_live` can return
   `Dispatch`. Process its oldest event immediately. The new arrival is
   already queued. Check `pressure(queue)` for full attempts, forced
   dispatches and rejected timestamps. See [drain policies](../../examples/platform-only/BURSTS.md).
2. Route by window or recording source before sampling. For a single key
   use `Button` and `sample`. For chords or alternatives use `Action`,
   `Binding` and `map_action`. Context zero stays active. Call
   `select_context` on context changes even with no new input.
   Blur and close release held controls.
3. Read counts before calling `reset_edges` or `reset_action`. A press and
   release between ticks both count. For their precise order keep the events.

## Runtime remapping

Use `ControlRow` with two controls and `sequence_ms` to require ordered
presses within an inclusive deadline. Zero keeps the existing chord behavior.
Set `first_release` or `second_release` for per-axis hysteresis. Build each
binding with `control_mapping` before installing it. The [profile contract](../../examples/platform-runner/CONTROLS.md#bsip-21)
specifies units, validation and the handling of repeated presses.

Call `switch_context(mut action, mut bindings, context, stamp)` on each
action before delivering input to a new context when the UI needs a
fresh press. This releases outgoing actions and blocks held controls
until released. Global aliases remain live. Use `select_context` instead
if an already-held key should immediately engage a newly enabled chord.
Both invalidate timed sequences in contexts that the caller leaves.

Keep each action and its binding storage together. The mapper owns their
latch and epoch fields. On remap, validate the replacement first, send Blur
to old actions to collect releases, then install fresh bindings. When
recovering from known event loss, clear held state with a lifecycle event
and mark the gap in your own recording metadata. A missing event cannot
be inferred from a clock gap.

## Text selection and replacement

Use `input.text_range(bytes, unit, anchor, caret)` on a single UTF-8
snapshot. Units are `.Utf8` bytes, `.Utf16` code units or `.Scalars` Unicode
scalar values. The result preserves direction in byte offsets. For
`A🐾日B`, a backward selection from UTF-16 offset 4 to 1 maps to bytes
8 to 1. Offset 2 would split the emoji and returns None. Invalid UTF-8
and out-of-range endpoints also return None. A code point boundary can
still split a combining sequence. Grapheme navigation belongs to the app.

For a committed insertion pass `input.replace_text(mut storage, used,
range, insert)` a validated byte range and a separate UTF-8 source buffer.
Use only bytes before used. Applied returns the new used count and
collapsed caret. Keep both endpoints at that caret for the next insertion.
An empty insertion deletes a selection. NeedBytes gives the total required
capacity. Invalid and NeedBytes leave all bytes unchanged. Enlarge storage
and retry the same commit if appropriate. A shrinking edit clears the
vacated portion of the buffer. These helpers do not keep an edit history.

For transient composition, `preedit_range(bytes, unit, start, length)`
works only with a known host unit. A negative or invalid position returns
None. Keep previews separate from committed text and discard them on blur.
Never apply both a DOM value update and a matching commit to the same
buffer. See the [host probes](../../examples/platform-only/README.md#text-entry-and-controller-lifecycle).
No helper reads a clipboard, requests focus or adds text to BSIR.

## Continuous controls

`sample_pointer` updates a `Pointer` from absolute motion in window coordinates
or accumulates signed relative motion in host units. Read x and y only while
`positioned` is true. Relative motion, capture changes, blur and close invalidate
the position. Read dx and dy once per interval and call `reset_motion`.
If either sum would overflow i32, neither changes. Consume the accumulated
motion, reset it and retry that event before advancing other state.

`sample_stick` tracks one `Stick { device: 1u64, axis: 0 }` selected by the
application. Axes 0 through 3 accept values from -32767 through 32767.
`known` distinguishes a centered stick from a missing reading. Blur, close
and matching device removal or addition clear the current reading. The low
and high reports survive until `reset_range`. Check `reports > 0` before
reading the range. Reset at reconnect if intervals must exclude old devices.

Both samplers return `Applied` on success and keep the last applied timestamp.
Other results leave state intact. Use the queue to enforce order across all
event kinds. See [control profiles](../../examples/platform-runner/CONTROLS.md)
for device slots and threshold bindings.

## Replay a local recording

Run `examples/platform-only/proof.sh web`, record canvas movement and save
the download. From a second shell at the repository root run

```sh
examples/platform-only/proof.sh samples < input.bsir
```

The [standalone Blood program](../../examples/platform-only/replay/main.blood)
reads at most 16 MiB from stdin. It treats the whole recording as one sample
interval for source 1 and controller 1, axis 0. It fails on an invalid stream
or sample overflow. The ordinary `replay` mode prints only the action summary.
See the [host provenance](../../examples/platform-only/reuse.json) for the
upstream event conventions. These samplers have no viewer dependency.

## Wheel and touch

Use one `Wheel` per unit and window. Pass events through `sample_wheel`.
Both deltas are fixed point with 256 counts per unit. Positive x goes right
and positive y goes down. Only matching units contribute. On overflow,
consume both totals, call `reset_wheel` and retry. A `WheelBinding` maps
one axis to an action impulse in a chosen context. Zero means all contexts.
`map_wheel` preserves the timestamp, skips zero deltas and saturates inverted
i32 minimum to i32 maximum. Keep unit policy in the app. See the standalone
[context profile](../../examples/platform-only/replay/profile.blood).

Use one `Touches` and an initially empty array such as `[input.Contact {};16]`
per window. Keep the same slots across ticks. `sample_touches` identifies
active contacts by event device, including ID zero. Read active x and y in
logical window coordinates. `lifetime` advances on each accepted down
and survives counter resets, even when IDs and timestamps repeat. A duplicate active down returns Invalid. Late moves and
ups after cancellation are ignored. A full array returns Overflow with no
mutation. Grow storage by copying existing slots and retry the event.

Up records a release at the final coordinates. Cancel retains the previous
coordinates. Blur and close cancel all active contacts. Read presses,
releases and cancels before `reset_touches`, which preserves active slots.
Keep raw events for exact history since a released slot may immediately be
reused. For shutdown without a host event, deliver Close before discarding
the sampler. Contextual touch bindings release on cancellation.

`replay_gestures` rebuilds one source through an inclusive timestamp using
caller-owned contact scratch space. Discard scratch after failure. Read the
[example and host limits](../../examples/platform-only/GESTURES.md) before
exchanging recordings.

## Pan, pinch and rotation

Use `sample_touches_at(mut state,mut slots,event,revision)` in place of
`sample_touches` when the coordinate transform can change. The original
entry point uses revision zero. Advance the revision before delivering
events in a new coordinate system. Preserve that boundary during replay.
Use `touch_pair(slots,first_id,second_id,revision)` for two distinct active
contacts sampled in that revision. Other contacts never replace them.
Discard the baseline when the pair disappears or the stream restarts.

Compare snapshots from the same stream with `pair_delta(start,current)`.
It returns None for changed ordered IDs, contact lifetimes, revisions,
backward timestamps or coordinates outside ±1,000,000,000. Divide
`twice_dx` and `twice_dy` by two for centroid displacement. For nonzero
spans, scale is `sqrt(after_sq / before_sq)` using real division and
rotation is `atan2(cross,dot)`, positive clockwise in a y-down space.
Coincident contacts still permit pan. Keep thresholds, smoothing and
gesture selection in the app. The [two-contact example](../../examples/platform-only/pair/README.md)
compares native and browser replay before any floating-point conversion.

## Sharing one window between controllers

Build a roster with `pad_slot` for each logical ID (1–8). Keep the full
roster in one stream. `claim_pad(mut slots,logical,device)` accepts a free
seat and an unassigned session ID, including zero. Missing seats, repeated
joins, duplicate IDs, occupied seats and malformed rosters return false
without changing ownership. The caller chooses which event means join.

Feed controller events to `route_pad` on every slot in order. Removal or a
fresh add for an assigned device clears that slot. Deliver the resulting
logical event to its bindings. To forget a controller on blur, queue loss
or explicit transfer, deliver the release from `assign_pad(mut slot,.None,t)`
before accepting another join. Direct assignment remains available for
intentional sharing. Never use an index or model name as persistent identity.
Hosts cannot detect an identical swap if every lifecycle edge was missed.

[Two-seat replay](../../examples/platform-runner/local/README.md) shows
distinct controls and contexts under one application's event stream.
