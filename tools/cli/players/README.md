# Test a playable application

From the checkout, use `tools/cli/bloodsport describe` to list players.
Each executable has a sibling JSON suite with commands, named scenarios and
expected observations. A suite cannot select an executable.

## Exercise a native window on Linux

Build [Launch](../../../examples/interactive-platform/README.md) with its
native toolchain, including SDL2 and wgpu-native. Install Xvfb, xwininfo,
libX11, libXtst and Python Pillow with XCB support.

```sh
examples/interactive-platform/native.sh --build
cli=tools/cli/bloodsport
player=tools/cli/players/launch-x11
mkdir -p target
echo '[{"tick":1,"stream":"window.width","within":[639,641]}]' > target/width.json
"$cli" play --adapter "$player" --suite "$player.json" --scenario jump \
  --assertions target/width.json --evidence target/window
"$cli" replay target/window/trace.json --adapter "$player"
python3 tools/cli/test_window.py
```

The adapter starts a private, cookie-authenticated Xvfb display with TCP
disabled. It sends Space, focus changes, a mouse click and Escape to the SDL
application there. The test observes the title, classifies the triangle from
window pixels and checks clean shutdown. There is no image after shutdown.
The screenshot time can vary. Replay compares semantic observations.

## Collect web evidence

Install Python Playwright and Pillow and set CHROMIUM if the browser is
outside /usr/bin/chromium. The fixture requests SwiftShader.

```sh
examples/interactive-platform/build.sh
examples/relay/build.sh
tools/cli/bloodsport play --adapter tools/cli/players/relay \
  --suite tools/cli/players/relay.json --scenario delivery --evidence target/web
python3 tools/cli/test_play.py
```

## Register your own checks

Pass a trusted adapter and suite by path from any working directory. The
[adapter protocol](../README.md#structured-replay-and-restoration-v2)
carries commands and observations. One zero-based tick here is one action.
When BLOODSPORT_PLAY_FRAMES is set, the adapter may save PNGs named
`0000.png`, `0001.png` and so on in that directory. See [transport.py](transport.py)
for the shared observation and screenshot callback.

Run `bloodsport schema play-assertions` for the JSON format. Supplemental
assertions append to the suite's checks. Use `values` for the exact ordered
list on a registered stream, including an empty list for no events, or
`within` for one numeric observation between inclusive bounds.

Choose a fresh directory for `--evidence` (up to 64 actions). Open
`timeline.html` locally for screenshots, observations and the earliest failed
input. Inspect `checks.json` for actual values and PNG digests. Re-run
`play` with the saved `case.json` and original scenario to check behavior.
`--on-failure` alone saves only failed assertions with a text timeline.
An interrupted adapter may leave partial images without a validated trace.
Keep evidence private until reviewed.

## Replay a pendulum between Chromium and the native solver

Build the [physics sandbox](../../../examples/physics) with the Rust, Wasm
and Blood toolchains. Both adapters read the same suite. The browser clicks
the real step and impulse controls. The native adapter uses the terminal
host's loader and calls the same Blood exports through its Python bindings.

```sh
examples/physics/verify.sh --web
cli=tools/cli/bloodsport
players=tools/cli/players
"$cli" play --adapter "$players/sandbox" --suite "$players/sandbox.json" \
  --scenario impulse --evidence target/pendulum
"$cli" replay target/pendulum/trace.json --adapter "$players/sandbox-native"
"$cli" inspect target/pendulum/trace.json --stream sim.changed
```

The suite probes an invalid body, applies an X impulse to body 2, takes
12 fixed steps, then restores the original graph. To test another sequence,
copy the suite and provide `"observe"`, `"reset"`, `{"body":2,"impulse":0.05}`
or `{"step":12}` commands. Each step command allows 1–60 ticks. Body indices
range from 0 to 255, impulses from −100 to 100. Exact replay compares
acceptance, frame, line count and whether geometry changed since load.
The browser compares canvas images and native compares wireframe vertices.
Agreement on those observations does not establish full solver or image parity.
The native adapter produces no screenshots.

## Stress an application input queue

Build the platform probe from the checkout root. Its test holds Space with
repeat, drops and restores focus, dispatches 513 synthetic key pairs in one
browser task and taps the canvas. Check the four early queue drains and
all 514 press and release events, including the focus-loss release.

```sh
out=target/platform-only/web
mkdir -p "$out"
cp examples/platform-only/index.html backends/platform-web/host.js "$out"
blood build platform_web --emit cdylib --target wasm32-unknown-unknown -o "$out/button.wasm"
tools/cli/bloodsport play --adapter tools/cli/players/input-probe \
  --suite tools/cli/players/input-probe.json --scenario backlog --evidence target/backlog
python3 tools/cli/test_apps.py
```

The last test requires both builds above. The included adapters write
`profile.json` with `--evidence`. Use `slowest_tick` to find the corresponding
input in the timeline. Each `action_ns` measures host elapsed time through
observation, including input dispatch, waits and readback. `screenshot_ns`
measures the separate capture callback or is null. These samples are outside
replay hashes and cannot establish solver throughput or GPU execution time.
