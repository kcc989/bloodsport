# Two controllers in one window

Run `examples/platform-runner/local/run.sh` on Linux with Blood 0.0.25,
SDL2 development headers (2.0.14+), a C compiler, Xvfb, xauth, Python
Playwright and Chromium (`CHROMIUM` overrides the executable). Add
`--installed-check` to package committed sources and audit a fresh host
SDK install. The script copies the runner model and SDK dependencies into
a temporary Blood workspace, runs its tests and builds native and WASM
libraries. The browser fixture serves only a local directory on loopback.

## Caller policy

[The Blood application](../model/local.blood) uses the existing BSIP
profile codec, exclusive controller slots and alternate action bindings.
Start and Back request seats one and two. Y relinquishes only the calling
controller. A seat keeps its keyboard binding when a pad leaves. Blur or
close clears every latch and claim. A replacement needs a fresh join.

`bs_runner_seat` writes one 104-byte BSIP profile with a keyboard scancode
and gamepad button (0–2) for the specified seat. Pass two independent
profiles to `bs_runner_mixed` with the single-window BSIR recording
(source 1), an exact event count and the conflict policy. Zero rejects
overlapping keys. One delivers a matching key once to each bound player.
The app keeps profiles fixed while replaying a session. Both bindings
feed the same action in that player's context. Unplugging the controller
while the key remains down keeps the action held. A repeated keydown
counts as a delivery without adding a second press.

## Checkpoints

The app validates the complete recording before seeking, including when
the prefix ends between events with identical timestamps. It reconstructs
each player's logical stream from that prefix and compares delivery counts,
edges, held state and last change time against per-player replay. The eight
output words contain presses, releases and held for each seat followed by
two keyboard delivery counts. This bounded example stops on overflow
(128 events). For longer sessions, retain slots and bindings incrementally.

SDL virtual gamepads and injected SDL key events on isolated X11 must
agree with synthetic standard gamepads and DOM key events in Chromium.
The same session runs with split A/B keys and explicitly shared A/A keys.
The 26 snapshots cover duplicate claims, simultaneous holds, disconnect,
index reuse, leave while held, reassignment, keyboard overlap, focus loss
and a backward seek. Chromium also tests keyboard-only fallback when
the Gamepad API is absent. Clocks and physical IDs stay host-local.
Physical devices, driver behavior and input latency are unverified.
