# Build independent clients

Start in a clean checkout on Linux x86-64. Run `scripts/bootstrap.sh` and
put `.tools/blood` on PATH. Use Python 3.10+, Playwright, Chromium at
`/usr/bin/chromium` and the [compiler prerequisites](../../README.md).
No example needs a world package, a prescribed application loop or a
global object registry. Applications and test scripts stay outside the kit.

## Start with cooked animation

```sh
export PATH="$PWD/.tools/blood:$PATH"
examples/assets/client.sh
```

The [client](../../examples/assets/client/reader/main.blood) selects
`assets` and `animation`. They share the internal Bloodshot core. The
application controls loading, cancellation and retry and explicitly samples
four times. It checks that the same time produces the same pose. The test
builds a generated rig, cooks its mesh and clip, compares native and browser
results and rejects corrupt raw and zlib data. The missing-file HTTP 404 is
intentional. The cooker runs in the checkout as an offline authoring tool.

## Reuse one archive

Run the remaining commands in the same shell. All destinations must be new.
Only trusted local archives and applications are supported.

```sh
work=$(mktemp -d)
python3 scripts/sdk.py "$work/host.tar.gz" --with-hosts
examples/assets/client.sh "$work/host.tar.gz" "$work/cooked"
python3 scripts/conformance/audio.py "$work/audio" --archive "$work/host.tar.gz"
```

The [audio app](../../examples/audio/main.blood) requests `bloodsport.audio`,
which includes the upstream `audio` package. Both declare the filesystem
grant. The app writes stereo PCM and spatial WAV files under
`$work/audio/sdk/target`. The checker verifies peak location, amplitude and
silence, then runs the browser mixer with the installed Web Audio modules.
This uses offline rendering and a deliberate streaming underrun. No native
audio driver or physical speakers are required.

For graphics, also install Pillow and set WGPU_HOME to the verified
wgpu-native prefix. The [Linux setup](../../docs/VALIDATION.md) describes
the Vulkan ICD used in testing.

```sh
python3 scripts/conformance/build.py scripts/conformance/edges "$work/edges" --archive "$work/host.tar.gz"
python3 scripts/conformance/check.py "$work/edges"
```

[Edges](edges/main.blood) selects `input` and `gfx`. Hold moves a marker
right. Each press and release moves it down. A tap entirely between steps
moves it down twice without moving it right. Blur releases a held button.
The app samples a caller-owned FIFO every 10 ms. Trace playback uses the
viewer's 60 Hz clock. Serve the web subdirectory on loopback to move the
pointer and preview a new marker. Scrub the slider to return to the recording.

The optional `pointer` mode on the triangle profile requires minor version 1
or newer. The host calls `trace_pointer(out, capacity, tag, x, y)` with a
writable triangle slice. Motion uses tag 3 with coordinates in a 640×400
surface. The app clamps the marker inside the image. A short slice or other
tag returns zero without writes. The checker compares real browser pointer
moves with native packets and samples the visible triangle.

For navigation, follow [Pilot's prerequisites](pilot/README.md), including
the Rust WASM target, C++17 and WASI SDK 25. This client uses no GPU.

```sh
python3 scripts/conformance/build.py scripts/conformance/pilot "$work/pilot" --archive "$work/host.tar.gz"
python3 scripts/conformance/pilot/check.py "$work/pilot"
```

Inspect either visual client locally with
`python3 -m http.server 8000 --bind 127.0.0.1 --directory "$work/edges/web"`
or substitute `"$work/pilot/web"`. Open http://127.0.0.1:8000 in Chromium.
Only serve the web subdirectory.

## Rebuild navigation recipes in Chromium

Use `scripts/conformance/nav-recipes.sh` from the repository root with
the Linux prerequisites above, Git, a C++17 compiler, wasm-ld and npm.
The check has a six-minute timeout. It installs and audits two separate
projects from one host kit. The first selects only `bloodsport.nav`,
builds Detour and exports five recipes using the native Blood demo.
The second selects only `nav_web`, builds the WASM adapter and loads
those recipes in Chromium. Only demo inputs and the test harness come
from the examples directory. No Rust solver or WASI SDK is needed.

To use the adapter in an existing app, pack with `--with-hosts` and
install with `--package nav_web`. Audit before adding build products.
Copy the installed `sdk/backends/nav-web` directory into your build tree
and run the following inside the copy.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3 prepare-generator.py
```

The preparation script checks the pinned Recast generator hash and
writes `recipe-generator.mjs` beside `recipe.mjs`. Keep the npm license
notices. Follow the [adapter instructions](../../backends/nav-web/README.md#rebuilding-linux-bsn1-recipes-in-the-browser)
for the import map, baking and mesh ownership. Older format 2 archives
with neither recipe file still support route queries. Repack if you
need baking. The installer rejects a partial pair.

On [4db501a](https://github.com/kcc989/bloodsport/commit/4db501a568558fc3ad402bc749029a5bcbd1bf46)
both independent builds passed, including all five recipes, 96 local route
checks and 12 queued arrivals in Chromium 156 on Linux x86-64. The
browser used local Playwright routes. This check is separate from the
four-client run below.

## Verify all four installations

With all the prerequisites above, the following command packs committed
HEAD once. It runs every application and rejects unexpected packages,
host adapters, FFI or filesystem grants and mixed source revisions.

```sh
proof=$(mktemp -d)
python3 scripts/conformance/services.py "$proof/run"
cat "$proof/run/services.json"
```

Each stage has a timeout. The summary identifies the archive, package sets
and artifact digests. The output directory retains clients and reports for
inspection. Generated binaries are for local validation. The checks do not
assert cross-machine binary reproducibility, hardware latency or redistribution
rights. Review [dependencies and notices](../../docs/REUSE.md).

## Recorded Linux and Chromium results

[All four clients](evidence/services.json) used the kit and sources from
`3268b1c664262cf5291fd9cfa3260d5117937c47` on Debian 13 x86-64. With warm
caches the run took 103.3 seconds. Chromium was 156.0.8078.79. The graphics
tests used SwiftShader. Pilot used the WASI SDK 25 steering kernel.

| Client | Measured result |
| --- | --- |
| Cooked animation | 42 Blood tests passed. Native and browser sample heights differed by at most 4.3e-9 on the 10,280-vertex fixture. Both compressed and raw payload checks passed. |
| Audio | 14 Blood tests passed. The 48 kHz stereo peak was at frame 3,600. Offline Web Audio and streamed buffer tests passed. |
| [Edges](evidence/edges.json) | 270 triangle records and three captures matched. Pointer previews matched at the center and two clamped edges. |
| [Pilot](evidence/pilot.json) | 360 positions and contact flags matched. The direct trajectory produced 45 contact steps. Steering produced none. |

For independent source attribution, see the [upstream inventory](../../docs/REUSE.md).
Edges and Pilot supply application policy. The original input queue, renderer,
Detour binding, Rapier wrapper, asset reader and mixer are used through their
installed APIs. The archive contains no proprietary application data.
