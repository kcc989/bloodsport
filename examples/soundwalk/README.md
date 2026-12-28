# Soundwalk

Make a portable listening comparison from a local WAV. Blood bakes a
16 × 12 metre courtyard, routes a moving source and renders the stereo
mix along each route. The resulting HTML contains all three mixes and
the overhead map. Press play, switch routes without restarting and
download the active mix as a WAV. Browsers that restrict local files
can use the [loopback instructions](#independence-and-checks).

For smaller standalone programs see [the first route](../nav/README.md)
and [the first mix](../audio/README.md).

## Build and run

Use Linux x86-64 with Python 3, the pinned Blood 0.0.25 compiler
(`scripts/bootstrap.sh` or set BLOOD to an absolute path), Clang 19, Git,
ar and a C++17 compiler. Run from the repo root.

```sh
examples/soundwalk/build.sh
python3 examples/soundwalk/render.py
```

Open **target/soundwalk.html**. The default clip uses eight seconds of
procedurally generated gravel contacts. Try a recording of your own.

```sh
python3 examples/soundwalk/render.py --input footsteps.wav --output target/yard.html \
  --start 1 3 --goal 15 6 --listener 8 3 --cost 6 --echo 0.1
```

Use a mono or stereo WAV within the audio package's import limits
(8 MiB and 60 seconds at the output rate). The renderer folds it to
mono, moves it at constant speed over the clip duration and cuts the
effect tail at the end. The defaults work without FFmpeg. Use
packages/audio/prepare.py for optional offline compressed conversion.
The selected HTML output is replaced on rerender. It contains the
original dry audio as decoded stereo samples and the three rendered mixes, so share only recordings you have permission to share.

## What to listen for

The listener faces toward decreasing Z, so increasing X pans right.
Coordinates are X then Z, measured from the top left of the map. Keep
both endpoints in open space for all scenarios. The middle strip spans
X 6–10 and Z 0–8. Direct treats every area equally. Costly surface assigns
a per-metre multiplier to this strip. Low costs may still select the direct
route. Barrier blocks X 6–10 through Z 9.5 and replans through the gap.
The sound quiets and loses high frequencies with distance. Echo adjusts the
delay wet fraction from zero to one. This is a designed distance response,
without acoustic ray tracing or simulation of sound transmission through walls.

## Independence and checks

build.sh stages only the sample, bloodsport.nav, bloodsport.audio and the
pinned Blood audio core. package.native is copied to the standalone
workspace as package.blood. The C ABI is local to this example. Python
packages the results, while Blood owns scene choices, queries and DSP.
The page uses the audio element's playback time to follow each polyline.
Changing routes or moving the listener replaces the mix and may briefly interrupt
audio. The browser does not need the native library.

With Playwright and Chromium installed, run
`python3 examples/soundwalk/check.py` after building. It tests playback,
switching, seeking, compact layout, exported channel balance and reuse
of a downloaded WAV as input. It verifies that manual stop and natural
completion close the live context and that replay starts at frame zero
with a fresh context.

If your browser disallows file URLs, generate into a dedicated folder and
serve it on loopback. This is also how the Chromium check loads the page.
It shuts down the server before the playback and download checks.

```sh
python3 examples/soundwalk/render.py --output target/listen/index.html
python3 -m http.server 8100 --bind 127.0.0.1 --directory target/listen
```

Then open http://127.0.0.1:8100/. A default run renders routes of 12.00,
15.31 and 18.55 metres. Each mix contains 384,000 stereo frames. On a Linux
x86-64 release build the three Blood calls took 23, 18 and 16 ms in one
run. WAV quantization, HTML packaging and compilation are outside that time.

## Interactive Blood WASM mixing

With WebAssembly enabled, click the map or adjust the X and Z sliders.
Reverse route swaps the emitter direction along the same polyline.
The player preserves playback time and updates Save WAV to the new mix.
All three native mixes remain available as a fallback if WASM is disabled.

The page embeds the dry stereo clip, so treat the HTML like the source
recording. Route planning still runs in native Detour at build time. Each
edit runs the shared mix.blood function in the browser over the whole clip,
using caller-supplied positions and 128-frame blocks for attenuation, pan,
the upstream state variable filter and delay. This synchronous example
suits short clips. Long inputs can stall the UI. It has no AudioWorklet
deadline guarantee. WASM input and output buffers live for the page lifetime.

In Chromium 156, 24 listener edits averaged 29.3 ms each for the default
eight seconds, including PCM16 conversion and excluding media startup.
All 2,304,000 PCM16 channel samples across three routes matched native.
The check also changes listener and direction during playback. Playback
time and exported PCM are tested, without checking physical speakers.

### Incremental playback

Choose **Play live** on a secure origin such as localhost. Move the listener,
choose another route or reverse the emitter. This mode hides the ordinary
audio player and download link. It uses a 48 kHz AudioWorklet with one
Blood WASM instance, a fixed dry input and a 128-frame stereo output.
A Blood std.hot handle retains the bus, SVFs and delay. Each call computes
the source position from the supplied polyline and current frame. The
filter history and delay survive edits. Starting live from a seek starts
with empty effects history. Stop live to return to the ordinary player,
which renders a complete WAV once using the final settings. The download
does not record the sequence of edits.

One edit can await acknowledgment and one newer edit can replace the
pending settings. On delivery, the processor applies the newest settings
at the next 128-frame boundary (2.67 ms of audio). Browser messaging,
device buffering and scheduling add latency. The UI reports the applied
frame. The processor releases its handle at stop or clip end and closes
the context through the page. Only stereo 128-frame quanta are supported.

check.py exercises the live controls in Chromium and also renders a
32,805-frame offline fixture with two scheduled route and listener changes.
All 65,610 float32 words matched the native shared library exactly, including
the 37-frame final block. One run took 13.6 ms of offline rendering time.
This measures throughput, without asserting an end-to-end latency bound.

### Direct sound and echo

While playing live, move **Occlusion** from zero to one. The caller's
slider value fades the direct path over one 128-frame block. The separate
send still feeds the ping-pong delay, so at full occlusion you can hear
only the echo when its mix is nonzero. Use `--echo 0` to isolate direct
attenuation. The filter processes the direct bus before the final blend.
The barrier changes navigation only. The sample keeps occlusion under
manual control so an application can substitute its own visibility model.

The worklet check sends occlusion values 0, 1 and 0.25 at the three
scheduled poses. In Chromium 156 every float32 word still matched the
native block renderer, with a 37-frame final block.
