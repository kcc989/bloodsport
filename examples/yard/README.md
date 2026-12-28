# Gravel Yard

Four moving sources produce short broadband contacts. The listener is
green and the four sources are orange. The second source darkens where
the application attenuates its direct path. Move the listener or adjust
the echo during playback. Restart discards the queued sound and resets
the effect tails and source gains. Stop releases the bus handle and closes
the example's AudioContext.

The application owns the paths, timing, listener, occlusion and PCM
generator in yard.blood. It imports bloodsport.audio without a scene
registry. Both builds use the same renderer, one fixed bus and four sends.
The adapters own only output. No assets or network requests are needed
during playback apart from loading the locally served app files.

## Build and listen

Use Linux x86-64 with the pinned Blood 0.0.25 toolchain, SDL2 development
headers, a C compiler and Python 3. Set BLOOD to the compiler's absolute
path if it is outside .tools/blood. Run from the repository root.

```sh
examples/yard/build.sh
(cd target/yard && ./yard)
python3 -m http.server 8100 --bind 127.0.0.1 --directory target/yard
```

The native application opens the default SDL device and plays one
2.73-second pass. It also writes yard.wav in its working directory.
Use SDL_AUDIODRIVER=dummy for a headless run. For the browser, visit
http://127.0.0.1:8100/ and press Play. The browser repeats the path until
Stop. Controls affect newly generated blocks. At most 4,096 stereo frames
(85.3 ms) are queued before device buffering. The application timer
can be throttled in background tabs. The missed counter reports the
worklet's unfilled frames.

## Verification

With Playwright and Chromium installed, run
`python3 examples/yard/check.py` after building. It runs the native
application on SDL dummy, compares every sample of a browser offline
render, checks reset and stale handles, then plays and restarts two
live browser sessions.

One Linux release run rendered 256 blocks of 512 frames in an average
of 121 µs per block, with a measured maximum of 3.68 ms against 10.67 ms
of audio. The rendering loop recorded zero additional Blood heap
allocations. These numbers exclude initialization, device submission,
file encoding and reset. Chromium 156 averaged 170 µs per WASM call in
the offline run, with all 262,144 float samples matching native. The JS
queue copies producer blocks. The browser test does not measure physical
speaker output or guarantee scheduling latency.
