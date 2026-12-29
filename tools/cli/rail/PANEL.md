# Drive Night Rail and verify a take

[Install this adapter outside the checkout](../recording/README.md#run-both-optional-examples) with the shared recorder.

Use the [SDK toolchain](../../../docs/SDK.md) with Blood 0.0.25, Python
3.11+, Pillow, Playwright, system Chromium (`CHROMIUM` overrides
`/usr/bin/chromium`), Clang with C23 and SDL2 development headers.
Run from the SDK checkout with a trusted local project. This adapter supports
Linux X11. Wayland-only sessions, mobile, Windows and macOS are unverified.
Both recording paths use Chromium during verification.

```sh
lab=$(mktemp -d)
cli=tools/cli/bloodsport
rail=tools/cli/rail
tools/cli/bloodsport kit "$lab/sdk.tar.gz" --with-extras
"$cli" new "$lab/app" --template rail --kit "$lab/sdk.tar.gz"
"$cli" test --project "$lab/app" --isolated
python3 "$rail/console.py" "$lab/app" "$lab/take" --host native
python3 "$rail/console.py" "$lab/app" "$lab/repeat" --replay "$lab/take"
"$cli" inspect "$lab/take/trace.json" --stream train.block --ticks 5:5
```

Use `--host browser` and a fresh directory for the canvas. Focus the
window or canvas and press Enter. Hold Up for a second to clear the red
signal at block five. Hold Down to brake, then release. Tap Space for
at least 100 ms to mark a frame. Press Enter to save. Escape, loss of
focus, uncertain activation or a two-minute timeout discard the take.
Start a fresh session after cancellation.

The 40 ticks start at Enter and run at 10 Hz. Stopping early releases
controls and the train coasts through the remaining ticks. A full take
still needs Enter to save. Mark up to six frames, or get frame 39 by
default. Two changes to one action within one tick are rejected.

## Reuse the controls

With `tools/cli` on the Python path, declare your own names and clock.

```python
from recording.actions import Map
from recording.surfaces import drive

mapping = Map("rail.panel.1", {"clear": "ArrowUp", "brake": "ArrowDown",
                              "mark": "Space"}, rate=10, ticks=40)
take = drive(mapping, poll, draw, ("Ready", "Recording", "Full"), verify)
events = mapping.validate(take.record())
```

See [console.py](console.py) for both host callbacks. Poll returns
platform events, monotonic nanoseconds and focused status. Verify raises
on uncertain activation. Draw receives the title, tick and an updated
record when transitions change. Use [Recorder directly](../afterglow/LIVE.md#use-the-recorder-in-another-adapter)
if the app already polls events. Only versioned action names and tick
transitions persist in `actions.json`. No raw keys, text or desktop
images are saved. Night Rail maps those actions to elapsed time and
signal state in `inputs.json`. Its Blood world advances and paints each
prefix using the same sources as the stdio driver.

## Check the evidence

Every successful take checks all 40 native and Chromium WebAssembly
outputs against the CLI trace for block, waits, direction, signal and
5,832 indexed pixels per tick. The CLI also restores tick 20 and checks
the remaining 20 inputs. PNGs show the app's marked CPU frames rebuilt
after recording. Live display updates can skip ticks. No screen capture,
GPU timing or presentation rate is measured.

Fresh replay checks the compiler version, registered source digest and
SHA-256 of the actions, inputs, trace and PNGs against `receipt.json`.
Use the same Python image encoder for byte equality. Receipts detect
drift and accidental corruption. They do not authenticate an untrusted
app. To test both windows, focus transfers, ignored input, bad marks,
corrupt evidence and fresh replay with Xvfb, xwininfo, libX11 and libXtst:

```sh
python3 "$rail/check_panel.py" "$lab/app" "$lab/proof"
```

## Check what rendered during the take

[Inspect the recorded public timeline](../MCP.md#read-a-pinned-live-timeline) using the CLI or MCP.

Use `--observe` for a version 3 receipt. The original mode and older
receipts still work. With the variables from above:

```sh
python3 "$rail/console.py" "$lab/app" "$lab/live" --host browser --observe > "$lab/live.json"
python3 "$rail/console.py" "$lab/app" "$lab/check" --replay "$lab/live"
cmp "$lab/live/observations.json" "$lab/check/observations.json"
```

Use `--host native` for SDL. The app paints completed prefixes during
recording and holds one tick open for input delivery. Stop after at least
two completed ticks. If more than six steps arrive at once, the take
fails. Reduce host load and start a new session. The CLI reports
`observed` separately from the 40 simulated ticks. In `observations.json`,
each observed tick names its simulation end in nanoseconds and records
block, waits, direction, green signal and SHA-256 of the app's 108×54
RGB8 surface or canvas. Marked PNGs remain separate replay outputs.

Replay rebuilds the state and pixels from the approved actions, then
checks the live prefix. A field or frame mismatch identifies the first
affected tick. Restore the matching app and capture, or start a new
take in a fresh directory. The [observer API](../recording/README.md#observe-public-values-during-capture)
is also available without either example.
