# Record a live Afterglow jump

Start with the [installed studio and tool paths](README.md#reproduce-a-motion-and-audio-regression)
on Linux. Use a trusted build, a local graphical session and a new output
directory. The native preview also requires SDL2 development headers and
libraries. Run from the checkout root.

```sh
tools=tools/cli/afterglow
python3 "$tools/live.py" "$lab/studio" "$lab/take" --host browser
```

Use `--host native` for an SDL window with a position marker driven by
the same Blood simulation. The Chromium window shows the studio canvas.

1. Focus the application window or canvas. Press Enter to start.
2. Wait a few ticks for ground contact, then hold Space briefly and release.
3. Press Enter again to stop and save. Escape or a platform blur cancels the
   take. The recorder waits at most two minutes, including setup time
   after the input controls become available.
4. Replay in fresh native and Chromium hosts with the command below.

```sh
python3 "$tools/tape.py" "$lab/studio" "$lab/repeat" --replay "$lab/take"
tools/cli/bloodsport diagnose --recorded "$lab/take/record.json" \
  "$lab/repeat/record.json" --inputs "$lab/take/inputs.json" \
  --select height --select impact_sha256 --output "$lab/review"
```

Recording writes `live.json` alongside the [ordinary tape evidence](TAPES.md).
Check `verified_live_buffers` for exact agreement between the live application's
motion and PCM and a new native and browser run after stop. The saved PNGs
are offscreen and canvas readbacks at ticks 12, 44, 84 and 119 during that
verification. The explicit replay checks the complete tape receipt again.
The last command compares the two selected fields in saved data only.

## Sampling and limits

The adapter uses the SDK window poll or canvas binding. Enter, Escape
and focus are controls. Only Space transitions enter the tape. It stores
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

The recorder rejects backwards timestamps, multiple transitions within
a tick, more than 32 transitions, queue overflow and unsupported simulation
results. Use a longer key press for a same-tick error. Afterglow accepts a
single landing per take. A second completed jump can fail even when the
events fit the tape. A failed take leaves no successful receipt.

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

The tests verified cancellation on SDL window focus loss and on Tab moving
focus away from the Chromium canvas. In automated Chromium an X11 window
switch did not consistently emit a canvas blur. Use Escape or the browser's
Cancel take button before switching applications. Keys sent to another
application are outside the recorder's input binding.
