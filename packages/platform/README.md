# Platform

[Start a standalone Linux or Chromium app](../../examples/platform-runner/external/README.md#first-run) with a local binding, focus pause and optional export.

[Check platform capabilities and reproduce the installed suite](../../examples/platform-only/contract/README.md#installed-suite).

See [recoverable configuration](../../examples/platform-runner/settings/README.md) for caller-owned staging, validation and selected-file publication.

[Build an independent reader and connect a live host](EXTERNAL.md).

Add `Dep { name: "platform" }` for portable data types, clocks, scheduling and
service results. Select a host backend in the application. The package owns
no windows, global event loop or simulation state.

## Run independent windows

Use one `Clock` per monotonic time domain. `advance` accepts ties and rejects
backwards samples. Allocate a `frame_slot(hz)` per presentation schedule
(1 to 1000 Hz). On each iteration call `schedule` for every slot with the
same timestamp. Pass the previous result's `wait_ns` as the next budget,
starting with the maximum time your application can wait. Handle `.None`
as an invalid rate or clock sample. Inactive slots keep the budget unchanged.
On resume the deadline starts from a new epoch. The application decides
how to use elapsed periods, when to simulate and when to present.

Route [input](../input/README.md) by source, including focus and close.
Track delivery delay with `observe_delay` and frame intervals with
`observe_frame` in separate caller-owned histograms. Pass inactive frames
through the frame clock to exclude suspended intervals. See the
[runner](../../examples/platform-runner/README.md) for independent loops.

## Bound fixed updates

Choose a separate `pacer(epoch_ns,hz)` for simulation and call
`plan_catchup(mut timer,now_ns,budget,policy)` at each presentation.
Use a positive budget and 1–1,000 Hz. An invalid rate, zero budget or
backward observation returns None and leaves the timer untouched.

`.Skip` matches `plan_steps` and reports the oldest excess deadlines as
skipped. `.Defer` returns the earliest due deadlines and retains the
remaining count in `deferred`. It returns zero wait while behind. Repeated
calls at the same timestamp continue where the prior batch ended. Calling
`pace` on that timer consumes outstanding work. Do not use phase for
interpolation until deferred reaches zero. Sustained overload can grow
the backlog, so choose when to skip or reset explicitly.

Use `step_ns(batch,i)` as the inclusive input cutoff. SDL event stamps
pair with `platform_native.Host.now_ns()`. Web event stamps pair with
`nowNs()` on the attachment. An rAF timestamp may precede input delivered
before the callback. Use one consistent time domain. See [Pulse timing
and replay](../../examples/platform-runner/external/README.md#fixed-simulation-under-variable-presentation).

## Request services explicitly

Check `support` for host features and handle each operation's result.
A browser feature can be available while permission is denied. The
[service matrix](../../examples/platform-only/SERVICES.md) covers individual
effects and teardown. Grant local reads only for an application-selected
root or file. Keep clipboard, export and replacement permissions separate.
Follow the [recording export example](../../examples/platform-runner/EXPORT.md)
for create-only saves and one-shot replacement of inspected recordings,
including filesystem assumptions and cleanup errors.

Run `examples/platform-only/proof.sh test` from the repository root for
isolated Blood tests. See the [host probe](../../examples/platform-only/README.md)
for native and browser prerequisites and live tests.

## Distinguish discovery from observed access

`platform.describe(caps,feature)` gives a Descriptor containing a Feature and
an Availability. Supported means a host route exists. Use the current
operation result to check access. For controllers, preserve the original
`Controllers` value for the count and pass it to `describe_controllers`.

| Availability | Meaning |
| --- | --- |
| Supported | Route advertised, access untested |
| Unsupported | No route |
| Ready | Query worked, including zero devices or a request for a larger buffer |
| Denied | Host explicitly rejected access |
| Unavailable | Query failed without a permission decision |
| Closed | Host was detached |

For a browser controller list call `host.pollPads()` while focused before
`host.controllers(ids)`. Pass that result and the supplied array length to
`platform.controller_result`. The snapshot represents the last poll. On
denial or temporary loss the host emits removals and clears held pad state
via routed events. Recheck on resume. A replacement at the same index gets
fresh events. A delayed disconnect from a different model is ignored.
Identical models sharing the same browser ID remain indistinguishable.
SDL controller IDs are scoped to the current attachment.

## Plan surface work separately from display discovery

Poll `platform_native.metrics(handle)` after draining window events or
decode `host.metrics()` with `platform.surface`. If the monitor disappears,
the display fields can read index −1, count zero and dimensions zero while
the live window still provides valid pixel dimensions.

Pass the optional snapshot, suspension flag and last successfully configured
pixel dimensions to `platform.plan_surface`. Supply zeroes for a new or
invalidated surface. Skip presentation on Suspended or Unavailable. On
Configure, resize renderer resources and remember the dimensions only after
success. Present means the dimensions match. GPU acquisition and device
errors still need their own handling. Set the remembered size to zero if
the backend invalidates a surface during suspension. Focus loss alone does
not imply surface loss. Applications choose when to pause.

## Map an absolute pointer into letterboxed content

Read a fresh surface for each window after handling resize or display changes.
On the browser high-DPI path call `host.refreshScale()` before draining events
to detect a changed device pixel ratio even when CSS sizes stayed constant.
A true result means it remeasured the canvas and synchronously emitted Resize.
It skips disabled, suspended and detached hosts. Reading metrics stays passive.

```blood
let .Some(view) = platform.fit_viewport(snapshot,320,180) else { return }
// Set the renderer's framebuffer rectangle to view.x, view.y, view.width, view.height.
if platform.map_pointer(view,mouse_x,mouse_y) is .Content {pixel_x,pixel_y,x,y} {
    draw_marker(pixel_x,pixel_y)
    select_cell(x,y)
}
```

All coordinates start at the top left. The fit rounds the constrained
dimension down, centers the result and gives odd leftover pixels to the
right or bottom. Zero extents or an aspect that leaves no drawable pixel
return None. Keep the returned view unchanged for drawing and hit testing.
Absolute motion and touch use logical integer cells. Their centers map
to framebuffer pixels, then pixel centers map to design cells. Each axis
uses its actual scale. The right and bottom limits are exclusive. Outside
means beyond the logical window, including a captured drag. Margin means
inside the window but in a bar. Neither selects the nearest content cell.
SDL's normalized touch endpoint 1 maps to the final logical cell. Negative
and above-range SDL touches use −1 and the extent as outside sentinels.

Handle relative motion as deltas in your own camera or cursor policy.
Focus, cancellation, button actions and simulation timing stay with the app.
The [viewport example](../../examples/platform-only/viewport/) shares one
Blood mapping function between SDL and a browser canvas.

## Place selections and text input regions

Use `platform.project_region(view, rect)` for an application-defined half-open
design rectangle, such as a caret or a run of selected glyphs. Its `pixels`
rectangle is for drawing. Its `logical` rectangle is for the window system.
The inverse uses both cell-center rounding steps from `map_pointer`. Adjacent
regions share an edge even with odd margins and fractional display scaling.
Invalid, out-of-bounds or collapsed rectangles return None. A caret needs
positive width. Choose a larger visual target or suspend text entry if it
disappears at the current scale.

Recompute the geometry from each window's own metrics after a resize or
display change. Derive the caret from the active end of the selection even
when it precedes the anchor. Text offsets do not specify glyph widths.
Your layout engine supplies design rectangles for shaped or multiline text.

After a user requests editing, enable `platform_native.text_input(handle,true)`
on the focused window. Submit the result's `logical` rectangle with
`platform_native.text_region(handle,rect)`. True means SDL received the hint.
SDL cannot confirm whether the OS honored it. Only the live, focused, active
text owner can submit a rectangle wholly inside the current window. Keep
draining `poll_entry` for every window. On blur clear editing, composition
and drag state. SDL releases capture and text ownership. A subsequent focus
event does not grant permission to resume editing. Stop the session explicitly
when editing ends. Do not retain a previous window's geometry.

In a browser, position your own input relative to the canvas using the
logical rectangle. The DOM manages candidate placement and selection.
`logicalPointer(canvas,event)` uses the same absolute coordinates as the
host for direct canvas events, including ancestor CSS zoom where the browser
exposes `currentCSSZoom`. Otherwise the factor defaults to one. Relative
movement is unchanged. Keep canvas padding and borders at zero.
See the [two-editor sample](../../examples/platform-only/viewport/#selection-rulers).

## Delayed pointer input

On native, use `platform_native.poll_any()` or the Physical branch of
`poll_entry` and keep `Routed.position` together with the event. Single-window
`poll` still returns the compact event alone. In the browser opt in with
`attach(canvas, emit, config, {positions:true})` and keep `event.position`.
Each sample contains signed logical x and y plus the logical width and
height. Off-window drags may be outside those bounds. The same four words
in that order decode via `platform.pointer_sample`. Nonpositive dimensions
are unavailable.

Absolute moves, unlocked mouse buttons and touch samples carry positions.
Relative motion, locked mouse buttons, controllers, keys, focus and resize
events have none. A browser cancellation synthesized from lost capture has
no reliable point. End the contact by ID. Release drag state on blur or
cancellation even if a pending sample still maps into content.

The native bridge stores the point on the SDL event and advances each
window's logical size in SDL size-event order. Touch fractions convert using
that size. Browsers snapshot CSS zoom and logical size at pointer dispatch,
before callbacks can move focus or change layout. Coalesced samples share
the dispatch extent. These are the inputs available from each host. An OS
or browser may combine earlier events. No framebuffer or camera history is
inferred from the dimensions.

Call `platform.map_sample(view,point,policy)` with a retained viewport to
hit-test the original layout, or pass the latest viewport and choose:

| Policy | Behavior when logical size changes |
| --- | --- |
| RequireExtent | Return None |
| KeepCell | Use the original logical coordinates |
| ScaleToWindow | Scale each cell center to the new window, preserving outside hits |

A mapped Margin or Outside is a valid result. Equal extents do not prove
that a camera, DPI setting or focus epoch is unchanged. If those matter,
keep an application revision and its viewport with the event and reject
expired revisions. Use a bounded history with your own overflow policy.

The native queue adds four i32 words per slot, 128 KiB across 16 windows
of 512 slots. No new per-event heap allocation is required there. The web
ring holds one optional sample per accepted event. Handle a full ring before
offering later events. BSIR v1 and `input.Event` are unchanged and do not
store this additional data. For replay keep a parallel bounded stream keyed
by source and FIFO ordinal, including empty entries, or record the resolved
app action. Timestamps alone cannot identify simultaneous samples.

## Poll for validated local changes

Use [reload.blood](reload.blood) for bounded tuning files. Keep one
`reload_state()`, one fixed live buffer and a stable validation function
per source. Each poll needs separate scratch space. All state changes run
serially on the application thread. No timer, directory scan or event
subscription is installed.

```blood
let .Some(ticket) = platform.begin_reload(mut state) else { return }
let result = platform_native.read_asset(root,b"tuning.txt",mut scratch)
let update = platform.finish_reload(mut state,ticket,result,scratch,mut live,valid)
if update is .Applied(generation) {
    apply_settings(generation,live[0..platform.reload_size(state)])
}
```

The application supplies `valid([u8]) -> bool` and decides when to apply
the result. Call from a safe point. The native example synchronously
opens the rooted key on each poll. Use separate staging and asynchronous
reads outside the frame loop for larger files. Pass Ready only after EOF.
For cooked assets retain the catalog's digest checks.

* Generation zero has no accepted bytes. The first valid file (even empty)
  publishes generation one. Identical bytes skip validation and callbacks.
  Only the used prefix is live. Ignore any old tail after a shorter update.
* Each new ticket supersedes outstanding ones even if the new read later
  fails. Consume each ticket once. `cancel_reload` invalidates a ticket.
  Stop and release the underlying request separately. Never reset state
  while old completions can still reach it or mix tickets across sources.
  Exhaustion returns None instead of recycling tickets.
* Missing, denied, unsupported, invalid, stale and oversized results retain
  the last accepted revision. Deletion does not unload anything automatically.
  Reappearing identical bytes are unchanged. Changes between polls can be
  missed. Exact comparison costs a full bounded read and detects equal-size
  edits even if the timestamp is unchanged. It cannot guarantee a coherent
  snapshot against a concurrent in-place writer.

In the browser call `readCurrent(handle, capacity, signal)` from
`platform-web/host.js` with an already authorized FileSystemFileHandle.
Pass the returned status through `read_result` and handle abort (−8)
with `cancel_reload`. An ordinary File is a snapshot and gives Unsupported
(−6) for refresh. Use explicit re-selection and `readSelected` instead.
The adapter never requests permission or opens a picker.

See the [independent tuning example](../../examples/platform-only/transfer/)
for working native and WASM calls.
