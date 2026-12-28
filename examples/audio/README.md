# Try a stereo mix

From the repository root on Linux x86-64, use Blood 0.0.25
(`scripts/bootstrap.sh` or set `BLOOD` to an absolute compiler path),
Clang 19 and shasum. The runner verifies the vendored audio core and
Bloodshot mixer extraction locally.

```sh
examples/audio/run.sh --first
```

The runner checks and tests an isolated workspace, builds
[first.blood.in](first.blood.in) as its only app source and runs it.
Look for `Stereo PCM verified. Mixed frames 100 through 107, one voice free.`

- Move a stereo clip into a mixer with one voice. Choose a distinct
  owner ID for each mixer whose voice handles may coexist.
- Schedule at frame 101, stop before frame 103 and mix four frames
  starting at 100. Stereo frame 101 occupies sample indices 2 and 3.
- Clear the output before reusing it. The mixer adds into the bus.
  Start the next clip at the mixer's current frame, 104. The expired
  handle cannot stop it. After mixing through 107 the slot is free.

The runner copies the template to `main.blood` and removes the unrelated
export list from [package.blood](package.blood). Both audio packages
declare filesystem capability. This first mix stays in caller memory and
opens no sound device. See [audio contracts](../../packages/audio/README.md)
for input limits, streaming, effects and gain conventions.

## Inspect actual output

```sh
examples/audio/run.sh
python3 examples/audio/browser.py
```

The first command needs Python 3 and writes `target/audio.wav` (stereo
PCM16 with a peak at frame 3600) and `target/spatial.wav` (float stereo).
The browser check reads both files and requires wasm-ld, Python Playwright
and Chromium. It tests WASM output, Web Audio and queue recovery.

For an installed native adapter run `examples/audio-sdl/run.sh --installed`
with Python 3, Git and SDL2 development files. It checks captured disk
output from a virtual driver. This excludes speakers and physical latency.
[Proximity](proximity/README.md) checks an installed two-package consumer.
[Soundwalk](../soundwalk/README.md) makes a playable HTML file from
generated contacts or a local WAV. [Navigation](../nav/README.md) also
runs independently.
