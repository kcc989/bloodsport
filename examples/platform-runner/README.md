# Two worlds, one event pump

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
  This example retains at most 512 keyboard, focus and close events (16,400
  bytes). At overflow native exits with the valid prefix and browser freezes
  scoring until reset. Replay counts edges, not display frames or window state.

## File contract and checks

`input.save_keys` and `input.load_keys` accept exactly 1–64 keyboard rows.
BSIP 1.0 starts with ASCII BSIP and little-endian u32 0x00010000. Each
16-byte row contains u32 action, u32 context, i32 primary code and i32
secondary code (0 for absent). Codes are 1–511 and chord keys must differ.
Use `input.key_mapping` to create an unlatched binding. The example further
requires exactly 40 bytes with global actions 1 and 2, in order, and limits
keys to the shared letter and Space codes. Pair the profile and BSIR file
yourself. Recordings contain no embedded profile or OS handles.

Run `./run.sh check` with Python Playwright, Chromium (`CHROMIUM`), Xvfb,
xauth, XTest and xwininfo. It builds in an isolated workspace, runs Blood
tests and drives both hosts. `./run.sh targets` emits macOS arm64 and
Windows x64 Blood IR only. It does not link or run on those systems.
The Bash wrapper is a developer tool. Windows binary standard streams,
native file dialogs and physical displays have not been verified.

The standalone members are model (runner), native (runner_native) and replay
(runner_replay). They use the existing [host integration](../platform-only/reuse.json)
and SDK mapper, pacer and recording code. No new upstream files or game assets.
