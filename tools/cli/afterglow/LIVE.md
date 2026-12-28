# Record a live Afterglow jump

[Install this adapter outside the checkout](../recording/README.md#run-both-optional-examples) with the shared recorder.

Start with the [installed studio and tool paths](README.md#reproduce-a-motion-and-audio-regression)
on Linux. Use a trusted build, a local graphical session and a new output
directory. The native preview also requires SDL2 development headers and
libraries. Live Chromium recording requires X11 and libX11. Run from the
checkout root.

```sh
tools=tools/cli/afterglow
python3 "$tools/live.py" "$lab/studio" "$lab/take" --host browser
```

Use `--host native` for an SDL window with a position marker driven by
the same Blood simulation. The Chromium window shows the studio canvas.

1. Focus the application window or canvas. Press Enter to start.
2. Wait a few ticks for ground contact, then hold Space briefly and release.
   Press the right arrow to mark the current tick for a frame capture.
   You can mark up to eight ticks.
3. Press Enter again to stop and save. Escape or a platform blur cancels the
   take. The recorder waits at most two minutes, including setup time
   after the input controls become available.
4. Replay in fresh native and Chromium hosts with the command below.

```sh
python3 "$tools/live.py" "$lab/studio" "$lab/repeat" --replay "$lab/take"
tools/cli/bloodsport diagnose --recorded "$lab/take/record.json" \
  "$lab/repeat/record.json" --inputs "$lab/take/inputs.json" \
  --select height --select impact_sha256 --output "$lab/review"
```

Recording writes `live.json` alongside the [ordinary tape evidence](TAPES.md) and a named action log in
`actions.json`.
Check `verified_live_buffers` for exact agreement between the live application's
motion and PCM and a new native and browser run after stop. The saved PNGs
are offscreen and canvas readbacks at the marked ticks during that verification. If no frames were marked, the
adapter uses ticks 12, 44, 84 and 119. The explicit replay checks the complete tape receipt again.
The last command compares the two selected fields in saved data only.

## Sampling and limits

The adapter uses the SDK window poll or canvas binding. Enter, Escape
and focus are controls. Only jump and mark transitions enter the action log. It stores
no text, unrelated keys, pointer data, desktop screenshots, wall clock or
absolute input timestamps. The browser serves staged application files on
loopback. No live control service is exposed.

The first Enter event sets the origin. A transition at elapsed nanoseconds
`n` gets tick `floor(n * 60 / 1000000000)`. Repeated keydowns do nothing.
An early stop releases a held Space on the stop tick. At two seconds the
120-tick tape is full and waits for confirmation. Input timing follows
events, so a slow preview may skip displayed ticks. Afterglow computes its
whole motion and stereo block from the current tape on changes. The
preview does not play audio.

The recorder rejects backwards timestamps, multiple changes of the same action
within a tick, more than 32 jump transitions, queue overflow and unsupported simulation
results. Use a longer key press for a same-tick error. Afterglow accepts a
single landing per take. A second completed jump can fail even when the
events fit the tape. A failed take leaves no successful receipt.

## Bind actions and verify focus

The default controls use Space for `jump` and the right arrow for `mark`.
Try the supplied alternative with up and left arrows.

```sh
python3 "$tools/live.py" "$lab/studio" "$lab/alternate" --host native \
  --bindings "$tools/arrows.json"
python3 "$tools/live.py" "$lab/studio" "$lab/again" --replay "$lab/alternate"
```

Bindings are a local JSON object of at most 1 KiB mapping each action to
a distinct key from `Space`, `ArrowUp`, `ArrowDown`, `ArrowLeft` and
`ArrowRight`. Replay uses names, so you can change bindings between
sessions. The live verifier checks the action contract, stop boundary,
hashes and the projection into the simulation and capture tape before
running both hosts. For recordings made before `afterglow.live.2`, use
`tape.py --replay` to verify the original tape and artifacts directly.

The browser binds only to its canvas. Playwright can emulate document
focus during a real window switch. This recorder disables that emulation
after navigation and calls the platform binding's `refreshFocus()` at
each poll to reconcile missed DOM changes. At start the X11 guard checks
the active window against the unique class assigned to the recorder
browser. It then watches only that window for focus changes and checks
activation until stop. An unverified window, focus loss or canvas blur
cancels recording. The guard selects no X11 keyboard events and saves no
window identifiers. The SDL host drains window events and checks focus and suspension
through the platform metrics snapshot.
Refocus before pressing Enter to start a new take.

## Use the recorder in another adapter

[`recording.actions`](../recording/actions.py) works without a window. Put `tools/cli` on the Python path. Declare the action
names, clock and upper tick bound. Supply only the platform event kind,
scancode and monotonic timestamp for your focused host. The host is
responsible for checking activation and cancelling on uncertainty.

```python
from recording.actions import Map, Recorder

mapping = Map("editor.2", {"select": "ArrowLeft", "drag": "ArrowUp"},
              rate=30, ticks=90)
take = Recorder(mapping)
for batch in focused_batches:
    for kind, code, ns in batch:
        take.event(kind, code, ns)
    verify_focus()  # Raise on uncertain activation, even on the stop batch.
    if take.stop is not None:
        events = mapping.validate(take.record())
        break
```

The recorder uses Enter to start and stop, Escape to cancel and the
SDK's Down, Up, Blur and Close events. Discard the recorder on a
`ValueError`. The versioned record contains at most 64 transitions,
one per action per tick, at 1–240 Hz for up to 4,096 ticks. Multiple
actions can change together. The application decides how those actions
affect simulation and which outputs to verify.

## Test without using the desktop

Install Xvfb, xwininfo, libX11 and libXtst alongside the host tools.
The test starts private X displays and sends window-scoped interactions
in each test session. It checks time boundaries, ignored input, loss of
focus, the SDL and Chromium command paths and their fresh replays.
Real-time inputs can fall on different ticks across sessions. The saved
tape is the reference for each replay.

```sh
python3 "$tools/test_live_tape.py" "$lab/studio"
```
