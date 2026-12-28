# Two controllers in one window

Run `examples/platform-runner/local/run.sh` on Linux with Blood 0.0.25,
SDL2 development headers (2.0.14+), a C compiler, Xvfb, xauth, Python
Playwright and Chromium (`CHROMIUM` overrides the executable). Add
`--installed-check` to package committed sources and audit a fresh host
SDK install. The script copies the runner model and SDK dependencies into
a temporary Blood workspace, runs its tests and builds native and WASM
libraries. The browser fixture serves only a local directory on loopback.

[The Blood application](../model/local.blood) reserves Start for seat one
and Back for seat two. Each seat has its own context, action state and
logical BSIR source. Both map action 1, using A for one and B for two.
Raw host IDs stay inside the session. Each checkpoint reruns the short
raw log, records routed logical events, then independently seeks each
player and checks presses, releases, held state and last change time.
The 128-event example stops on overflow. A longer session can maintain
slots and bindings incrementally and flush completed recording segments.

SDL virtual gamepads on isolated X11 and synthetic standard Gamepad
snapshots in Chromium must agree on all six checkpoints. One device
attempts to join both seats. Both players press together, then player
two tries to take the occupied first seat. Unplugging player one releases
only that player. A replacement pressing A before joining is ignored,
including on Chromium's reused index zero. A fresh claim and press then
work. Moving focus away releases both seats. Clocks and physical IDs are
host-local, so the cross-host comparison uses action counts and held flags.
This exercises software routing and browser polling. Physical devices,
driver behavior and input latency are unverified.
