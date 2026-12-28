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
