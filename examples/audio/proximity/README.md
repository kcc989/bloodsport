# Proximity mix from an installed SDK

Run `examples/audio/proximity/run.sh` from a checkout with Blood 0.0.25
(set BLOOD to the compiler), Clang and LLD 19, a C++17 compiler, ar, Git,
Python 3.10+, Playwright and Chromium. Use Linux x86-64. The native archive
build fetches the pinned Recast checkout unless RECAST_SOURCE points to
a clean local copy. No physical sound output or graphics is required.

The script packs the committed SDK with host sources and installs
`bloodsport.nav` and `bloodsport.audio` into a temporary workspace. The
only transitive Blood package is upstream `audio`. It checks that physics
and graphics were excluded. The installed native navigation manifest
links the Detour archive. The browser uses package.web. This sample uses
only the pure neighbor index, so its WASM module needs zero host imports.

To use your own SDK archive, create an independent directory and run
the install command from your checkout, replacing both paths.

```sh
python3 scripts/sdk.py /path/to/kit.tar.gz --install /path/to/client/sdk \
    --package bloodsport.audio --package bloodsport.nav
```

Copy `mix.blood.in` to `app/mix.blood` and the corresponding app manifest
to `app/package.blood`. The source suffix keeps the sample outside
audio_demo's compilation unit. See run.sh for workspace membership,
linking and target selection. The application owns the emitter array,
listener path, input signal and all output storage. No scene graph,
simulation service or scheduler is installed.

## Rendering contract

`proximity_mix` accepts eight XZ pairs, 64 listener XZ pairs, 8,192
mono input samples at 48 kHz, a wet fraction, 16,384 writable stereo
floats and 64 writable u32 masks. The host provides non-overlapping
buffers. Each bit in a mask identifies one selected emitter.

The caller's example policy selects up to two emitters within three
units. It deliberately feeds them the same test signal. Each emitter
has a dedicated gain ramp. An inactive source resets its ramp, leaving
the shared effect tail intact. The bus filters the direct signal at
5,400 Hz and uses a 30 ms ping-pong delay with feedback 0.25. The mix
function owns one index, bus, scratch array and set of send states for
the entire 64-block call. For continuous rendering retain those values
across calls as in [Lockgate](../../lockgate/README.md).

## Checks

Python generates deterministic broadband noise and compares each mask
with an exhaustive distance and slot ranking. The listener leaves all
sources for the last 16 blocks. The direct signal decays while the wet
mix still carries a tail. Chromium runs the installed WASM and sends
each 128-frame block through the installed Web Audio queue to an
OfflineAudioContext. The test compares every output sample against
native Blood at 35% wet with a 1e-6 tolerance. On Linux and Chromium
156 all 64 masks matched and maximum absolute sample difference was
zero. This is an offline correctness check, excluding device timing.

The WASM call renders the whole mix. Submission is incremental. The
producer reserves four 128-frame blocks at a time, verifies that a fifth
is refused and waits for each drain before refilling. The 512-frame
peak is 10.67 ms of queued PCM at 48 kHz. This measures queue depth
only. Offline suspension controls the refill times.

One pass refills on time. A second pass delays the first refill by
128 frames (2.67 ms). Checks require exactly one gap and one recovery,
silent missing frames, uninterrupted source order and silence after
the last block. Maximum sample difference was zero in both passes.
