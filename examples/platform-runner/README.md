# Two worlds, one event pump

For two independently mounted canvases sharing a Blood model, see [Embed Pulse twice](embed/README.md).

For two controllers sharing a single focused window, see [two-seat replay](local/README.md).

For a smaller standalone app that persists one key with recovery, see [Save and restore one binding](settings/README.md).

For a separate application workspace with no repository dependency, see [Pulse](external/README.md).

Copy this example to start an application with two independently focused
views and no engine-owned ticks. North counts single-key presses at a
30 Hz presentation budget. South counts chords at 60 Hz. The scores advance
on input, even between presentation deadlines. Click to focus. Escape
closes just that view. The default profile binds Space and J+K.

Use Blood 0.0.25 on PATH and SDL2 development files for native builds.
From this directory, try the following commands.

```sh
./run.sh export ABC > keys.bsip
./run.sh native keys.bsip > session.bsir
./run.sh replay keys.bsip session.bsir
./run.sh web
```

ABC means A in North and B+C in South. Uppercase A–Z or a literal space
are supported. Use `export ' JK'` for the defaults. The native example displays
scores in window titles. If the OS stacks both windows, move one aside.
After closing both, the native executable writes the recording to stdout
and frame counts to stderr. Keep stdout redirected to a new file.

Open http://127.0.0.1:8080 and load keys.bsip, then inspect session.bsir.
Or select keys, apply, play and download both files to replay with the
native command. Loading or applying a valid profile clears the recording
and scores. It does not reopen closed panels. Inspecting a recording
reports scores under the active bindings without replacing live input.
Only files chosen explicitly by the caller are read. No persistent storage,
file service grant or network transfer of profiles is needed.

To create a new Linux file with relative timestamps, use
`./run.sh save "$PWD/relative.bsir" < session.bsir`. The [export guide](EXPORT.md)
covers no-replacement writes, browser downloads, Save As, cancellation and
the headless fake. The separate [replacement command](EXPORT.md#replace-an-existing-recording-explicitly) requires a valid existing recording. The web app always exports a relative snapshot.

## Switch contexts while running

```sh
./run.sh context > contexts.bsip
./run.sh native contexts.bsip > context.bsir
./run.sh replay contexts.bsip context.bsir
```

Press A then B within 400 ms. Hold B and press ↑ to switch to chord
mode. Release B, then hold B and tap A. This should score twice and
release twice in the focused window. Each view has independent mode
and input state. Press Start on a controller to enable the global stick
alias. The sequence and chord work without a controller.

On the web, choose two distinct chord keys and select **Apply contexts &
reset**, or load contexts.bsip. Adjust the sequence window (1–5,000 ms),
deadzone, press threshold and release threshold before applying. Download
bindings and recording together. Both the inspector and headless replay
report North followed by South, each as four numbers in order — presses,
mode (1 sequence or 2 chord), releases and held (0 or 1). For the steps
above in North expect `2 2 2 0`. The [application model](model/context.blood)
reconstructs mode from recorded Up-arrow edges, preserving tied timestamps.
Escape becomes a Close event in this mode.

## Assign a controller

```sh
./run.sh pad > controls.bsip
./run.sh native controls.bsip > pad.bsir
./run.sh replay controls.bsip pad.bsir
```

On the web use **Apply pad & reset** or load controls.bsip. Focus North,
tap Start on the intended standard controller, then push left stick X to
the right. Return to center between presses. Focus South, tap Start again,
then hold the primary mouse button and the bottom face button together.
In either panel, tap Start on another controller to take over. Blur,
disconnect or controller index reuse clears the assignment. Release and
press again after claiming. The example waits for new events and never
assumes a previously held input transferred.

The default stick threshold of 16384 applies to the positive half-range
remaining beyond a deadzone of 4095, so the first accepted sample is 18432.
Use a negative threshold to reverse direction. The browser form can export
changed thresholds and pad buttons for either host. Start (9) is reserved
for assignment. Buttons 6 and 7 are outside the shared SDL button subset.
A browser may require interaction with the pad before revealing it. If
controller access is denied or unavailable, select the keyboard profile.

## Adapting the loop

* The native loop drains `platform_native.poll_any` once, filters by handle,
  and records stable logical sources 1 and 2. It removes a closing window
  from dispatch immediately and releases its handle after the drain.
  Each browser canvas has its own detachable listener set.
* Each native view owns a `platform.frame_slot(hz)`. Pass a common monotonic
  time, the application's active flag and the remaining sleep budget to
  `platform.schedule`. Feed each returned wait into the next call, then sleep
  once. An inactive slot contributes no wait constraint. Its first active
  poll starts a fresh epoch. Reject a missing deadline (bad rate or clock).
  The browser uses rAF and Blood's pacer relative to the last focus.
* The template coalesces missed presentation periods into one frame
  counter increment. Put rendering there. For simulation, choose a separate
  clock and policy such as `platform.plan_steps`. There is no implicit tick.
* The example recomputes action totals from the bounded BSIR prefix on
  input changes, never on idle frames. For long sessions use
  `input.map_action` with mutable bindings per stream and rotate recordings.
  This example retains at most 512 events, including pad and mouse buttons and stick changes in controller mode (16,400
  bytes). At overflow native exits with the valid prefix and browser freezes
  scoring until reset. Replay counts edges, not display frames or window state.

## Keyboard file contract and checks

`input.save_keys` and `input.load_keys` accept exactly 1–64 keyboard rows.
BSIP 1.0 starts with ASCII BSIP and little-endian u32 0x00010000. Each
16-byte row contains u32 action, u32 context, i32 primary code and i32
secondary code (0 for absent). Codes are 1–511 and chord keys must differ.
Use `input.key_mapping` to create an unlatched binding. The example further
requires exactly 40 bytes with global actions 1 and 2, in order, and limits
keys to the shared letter and Space codes. Pair the profile and BSIR file
yourself. Recordings contain no embedded profile or OS handles.

Run `./run.sh check` with SDL 2.0.14+, a C compiler, Python Playwright, Chromium (`CHROMIUM`), Xvfb,
xauth, XTest and xwininfo. It builds in an isolated workspace, runs Blood
tests and drives both hosts. `./run.sh targets` emits macOS arm64 and
Windows x64 Blood IR only. It does not link or run on those systems.
The Bash wrapper is a developer tool. Windows binary standard streams,
native file dialogs and physical displays have not been verified.

The standalone members are model (runner), native (runner_native), replay
(runner_replay) and save (runner_save). They use the existing [host integration](../platform-only/reuse.json)
and SDK mapper, pacer and recording code. No new upstream files or game assets.


See [portable controls](CONTROLS.md) for the BSIP 2.0 and 2.1 contracts and host
integration notes. The check drives the Blood native app using XTest
keyboard and mouse events. A second two-window driver uses SDL virtual
controllers and an SDL mouse event. Python frames its routed trace as
BSIR, then native Blood and Chromium WASM replay it. Chromium also runs
the live app against a controlled Gamepad API fixture and Playwright
pointer events. These checks do not measure physical controller latency.
