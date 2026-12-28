# Pulse · An independent platform app

Pulse records one configured key. Its beat pauses on focus loss. The native
window shows the state in its title and the browser draws a strip. Both
hosts use the same Blood model and can replay each other's checked files.

## Create a separate workspace

From the Bloodsport checkout with Blood 0.0.25 on PATH, run

```sh
examples/platform-runner/external/stage.sh "$HOME/pulse-demo"
cd "$HOME/pulse-demo"
blood check
```

Choose a new directory. The script refuses an existing destination. The
result has its own workspace, application packages, SDK source copies and
web host. It needs no parent checkout, repository registry, graphics backend
or game data. Run the live host commands inside that directory.

## Record on Linux

Install Clang and SDL2 development files. Use a local filesystem supporting
anonymous temporary files and linking them into place. Choose a fresh
absolute output path. Native export never replaces an existing file.

```sh
./run.sh record pulse.cfg "$PWD/session.bsic"
./run.sh replay pulse.cfg session.bsic
```

Focus the window, press K twice, then press Escape to close and save.
The title counts presses/releases and displays the current beat. Holding
the key while switching focus counts one release. The beat resets to zero
until focus returns. Replay prints `Replay 2/2` for two complete presses.

Config and replay arguments are relative keys rooted at the staged
directory. The picker receives the absolute output path separately. The
application does not request a general filesystem capability. On commit
failure the session is lost. Use a fresh name for the next run.

## Record in a browser

```sh
./run.sh web
```

Visit http://127.0.0.1:8080 and select the staged pulse.cfg. Only public/
is served. Focus the strip and press K. **Download** requests a new file.
**Save as…** requires a supported secure-context picker and user activation.
The browser may offer to replace an existing file. **Replay** checks a
selected file in scratch storage without changing the live counts. **Stop**
discards live input and releases the host, file requests and WASM allocation.
Reload to start over. Move a download under the staged directory to use
the native replay command. The app never uploads selected files.

## Adapt the app

- Edit pulse.cfg or generate one with `printf J6 > second.cfg`. Use exactly
  one uppercase ASCII letter and one digit from 1 to 9, without a newline.
  The letter selects the physical key using US key positions. The digit
  sets presentation beats per second. Replay requires the same key but
  accepts another rate.
- [model/pulse.blood](model/pulse.blood) owns event filtering, replay rules
  and beat policy. The app samples elapsed periods from a focus epoch,
  skips missed beats and never schedules simulation steps. The native
  loop polls every 8 ms while active and 40 ms while inactive. Browser
  painting follows requestAnimationFrame.
- [native/main.blood](native/main.blood) checks window, keyboard, rooted
  asset and create-only output capabilities. [public/app.js](public/app.js)
  checks local reads, download and picker routes. A capability check does
  not guarantee that a later request will succeed.
- Only the selected key and focus changes enter the log. The app uses the
  key's scancode as its source ID. It accepts those four event tags and
  validates every payload before replay. Up to 256 events fit in 8,208
  bytes. At capacity native saves and closes. The browser freezes the log
  for export. A snapshot ending mid-press can have unequal counts.
- The browser copies the used prefix before calling `input.finish_checked`.
  The native loop finalizes after closing. Both rebase to zero and append
  a 12-byte BSIC trailer. `input.checked_prefix` checks CRC-32, framing and
  supported tags. CRC-32 detects accidental corruption only. Replaying
  the bounded prefix on changes keeps the example simple. For long
  sessions, process events incrementally instead.

## Repeat the integration test

Use Linux with Xvfb, xauth, xwininfo, libXtst, Python Playwright and
Chromium installed. Set CHROMIUM to the browser executable if needed.

```sh
CHROMIUM=/usr/bin/chromium ./run.sh check
```

This builds both entry points. A private Xvfb receives XTest key and focus
events. Headless Chromium exercises the file input and downloads. The test
controls picker callbacks and writes to a real disposable origin file.
It compares exports and replays each host's file on the other. Native OS
picker dialogs, physical keyboard timing, macOS and Windows are unverified.

## Run without a display or native SDK

From the checkout you can stage a second workspace with only the pure
packages and the CLI. It omits SDL, the browser bridge, window code and
asset services. The model and CLI require no FFI grant. The full workspace
also includes this command.

```sh
examples/platform-runner/external/stage.sh "$HOME/pulse-reader" --headless
cd "$HOME/pulse-reader"
./run.sh check
./run.sh headless K4 exact < "$HOME/pulse-demo/session.bsic"
./pulse-replay K4 10ms < "$HOME/pulse-demo/session.bsic"
```

Use Blood 0.0.25 and Python 3 for checks. Running the built reader only
requires its normal system runtime. Supply the two-byte config directly
and a complete checked Pulse recording on stdin. The example prints
presses/releases, final held state and the number of nonempty batches.
Wrong keys, oversized inputs, corrupt files and unsupported schedules fail
without publishing replay totals.

[cli/main.blood](cli/main.blood) supplies the clock, input cursor, bindings
and scheduling function. The exact policy drains each distinct timestamp.
The 10 ms policy rounds up from the recording epoch, saturating at u64 max.
Both skip idle gaps and drain ties in order. A batch can contain a press,
blur and resume. Processing every event preserves release counts. Compare
held state and edges across schedules, not batch count. Replace the
`fn(u64)->u64` argument to `run` with your own deadline policy. It receives
the earliest pending timestamp and must return a monotonic deadline at or
after it. No sleep, display or wall clock drives the replay.

## Add graphics or audio at the application boundary

Pulse does not initialize GPU or audio devices. The following source paths
refer to the Bloodsport checkout. Add only the adapters your host needs.

- For SDL and wgpu-native, follow `examples/interactive-platform/native.c`.
  That C host owns a window ID and uses `bs_window_surface` from
  `backends/platform-native/surface.h`. Use that ownership path if you need
  the C bridge. Do not extract private IDs from Blood handles. Select a
  compatible adapter and format, then configure from pixel dimensions.
  In a Blood loop use `platform.plan_surface` to skip missing or suspended
  snapshots. Resize only after draining events. Handle acquisition loss and
  present failures separately. Release views, unconfigure and release the
  surface before destroying its window.
- On the web choose a WebGPU canvas context instead of the existing 2D
  context before drawing. See `examples/interactive-platform/index.html`.
  Keep `attach` and focus handling in the app. Rebuild size-dependent
  textures on backing size changes and stop submitting on device loss.
- For Linux playback, add `backends/audio-sdl` and provide `audio_sdl.Host`
  in the host only. Open one paused device. Submit bounded interleaved
  stereo f32 at 48 kHz, resume, and refill against queue depth on the
  owning thread. Decide whether to pause or clear on blur. Close audio
  before shutting down SDL. See `examples/audio-sdl`.
- On the web resume an application-owned AudioContext from a trusted
  gesture. Use `backends/audio-web/output.mjs` to schedule decoded buffers
  in context seconds. Stop voices and close the context during teardown.
  Keep audio scheduling separate from input nanoseconds and visual beats.

These integration notes describe optional paths. The Pulse test exercises
neither GPU presentation nor audio output.

## Fixed simulation under variable presentation

Run `./run.sh check` in the staged workspace. The headless installation
compares Blood with an integer deadline calculation. The full installation
adds Linux SDL/X11, Chromium and WASM. Normal recording stays independent
of the optional simulation probe.

[The timing model](model/timing.blood) consumes host observations using
one 60 Hz pacer and a 64-event FIFO, with three updates allowed per frame.
It calls `platform.plan_catchup` once per observation. Within each batch,
`step_ns` supplies the inclusive cutoff for `input.pop_due`. A late event
can only affect an update after the host has delivered it. Ties retain
insertion order. Overflow or an undrained final input fails the probe
without publishing a partial CLI report.

- Skip retains the latest deadlines. Overdue keys go to the first retained
  update. Defer retains the earliest deadlines and keeps outstanding work
  for later frames. A zero wait does not require an immediate loop. This
  app waits for the next presentation callback.
- Resize is independent of the simulation clock. Blur drains queued input
  through the blur timestamp, releases held keys and suspends simulation.
  The next focus starts a fresh epoch without paused time or prior debt.
- The app ignores rejected backward frame observations and fails on
  regressing input. For a deliberate clock reset, settle the previous
  FIFO and start both a new pacer and a new queue. Do not compare input
  timestamps from one epoch against deadlines from another.

The [headless fixture](cli/timing_test.py) includes a 250 ms observation,
a backward frame, a resize, tied transitions and a pause spanning several
seconds. Eleven periods exceed one frame's budget. The modes place the
same key at 216,666,667 ns and 33,333,334 ns respectively. The integer
oracle compares every delivered key, cutoff, age and summary field.

### Live host observations

The [native probe](native/timing.blood) varies its requested waits among
7, 28 and 13 ms. Chromium uses requestAnimationFrame. Each intentionally
stalls for 120 ms on the first K down. XTest changes focus and resizes
the window. Playwright drives the browser keyboard and canvas focus.
The test resizes the canvas and simulates visibility events. Both
observation streams run through both native Blood and Chromium WASM.
These are recorded frame times replayed through the scheduler. They do
not measure GPU presentation or physical key latency.

One Linux cloud worker run observed the following. Age is measured from
the event stamp to the frame handling it, or to blur dispatch if drained
there. SDL stamps use whole milliseconds. Browser stamps begin at host
dispatch. Each row includes two presses and two releases. SDL also sent
an Up at focus loss, while Chromium released the button through blur.

| Trace | Mode | Max frame gap ms | Steps | Skipped | Peak deferred | Max steps/frame | Key ages ms in order |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| X11 | Skip | 149 | 23 | 6 | 0 | 3 | 120, 0, 13, 13 |
| X11 | Defer | 149 | 29 | 0 | 6 | 3 | 120, 0, 13, 13 |
| Chromium | Skip | 127.3 | 28 | 4 | 0 | 3 | 121.3, 6.3, 1.3 |
| Chromium | Defer | 127.3 | 32 | 0 | 4 | 3 | 121.3, 6.3, 1.3 |

For manual Linux tracing, run `./run.sh timing > frames.bin`, focus
the window, press K, wait for release processing and press Escape within
512 observations. Run `./run.sh headless K4 defer < frames.bin > report.bin`
or substitute skip. These are private binary test streams. The normal
checked recording format is unchanged. See [the oracle](cli/timing_test.py)
for the little-endian layouts.
