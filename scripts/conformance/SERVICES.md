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
