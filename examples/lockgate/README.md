# Lockgate

Run four dynamic balls through a lock gate and over a narrow bridge.
The same Blood application drives Rapier, retained Detour corridors,
avoidance and stereo effects in a Linux shared library and in the browser.
The packages share no mandatory world or scheduler.

## Run

Use Linux x86-64, Blood 0.0.25 (set BLOOD to the compiler path), Clang
and LLD 19, a C++17 compiler, ar, Git, Rust 1.90.0 with the
wasm32-unknown-unknown target, WASI SDK 25 (set WASI_SDK_PATH), npm and
Python 3. Cargo and npm use the repository lockfiles. Recast is fetched
and checked by packages/nav/build.sh unless RECAST_SOURCE points to the
pinned checkout. Build from the repository root.

```sh
examples/lockgate/build.sh
python3 examples/lockgate/check.py
python3 -m http.server 8100 --bind 127.0.0.1 --directory target/lockgate
```

The build runs the native application and writes its reference data under
target/lockgate. Rerun that phase alone with `python3 examples/lockgate/native.py`.
The optional check requires Playwright and Chromium on PATH. Open
http://127.0.0.1:8100/ and press play. Seek to five seconds for a gate
contact, then to eight seconds for the first crossing. Change listener X
or Face south and press Remix. The audio clock drives a replay of the
browser's own simulation. Remix renders the whole clip and may interrupt
playback. The native reference files are used only by the comparison test.

## What the caller controls

- simulation.blood.in is shared between builds. The only substitution
  adds the browser navigation service to the effect list. Native and
  browser route helpers translate the package APIs to a waypoint.
  Both use the same triangle recipe, wall, endpoint IDs and steer settings.
- At 50 Hz the app reads a snapshot of every body before issuing velocity
  commands. It projects the actual XZ positions into retained ground
  corridors and blends desired and Detour avoidance velocities. Rapier
  integrates gravity and collision response in two substeps. The app
  preserves vertical velocity. It never writes a body's simulated position.
- A permanent wall at X 5–7 and Z 3–7 exists in both systems. A separate
  physical gate at X 11 opens after 285 ticks. It is intentionally absent
  from the navigation mesh to exercise progress blocked by physics.
  The caller gives the leading body access to the bridge. Others wait at
  staggered positions. This prevents all four from crowding the entry.
- The ground mesh stops at the channel. The app switches to direct driving
  near the oriented departure of link 71, holding the corridor there while
  the physical ball moves across the span. Only after observing arrival
  at the far end does it acknowledge the link and resume ground following.
  Acknowledgement moves only the navigation cursor. It cannot teleport a ball.
- sound.blood turns measured speed into rolling noise, changes damping on
  the bridge and adds an impact at gate contact onset. Four independent
  SpatialSend states route into one SpatialBus with a filtered direct
  signal and an echo send. Distance and listener orientation control stereo
  gain. The 48 kHz renderer emits 960 frames per physics tick. The sound
  design is illustrative and uses no external samples.

## Measurements and checks

A 20-second replay produced 2,650 corridor queries, 600 queries with extra
turns and 212 steering changes larger than 0.2 m/s in summed absolute XZ
components. The run recorded 92 gate, 16 inter-body and 155 bridge contact
samples. These count touching pairs each tick, including sustained contact.
All four bodies crossed and arrived. The minimum center distance was
0.49990 m for 0.5 m diameter balls. Maximum sampled XZ difference between
a physical position and its ground projection was 0.00318 m.

One release run took 31.5 ms for native simulation and 154 ms for native
audio. Chromium 156 took 355 ms for simulation and 126 ms for audio in
one run. These totals include application and binding work, excluding
compilation, display and playback. They are offline throughput measurements.

The native test checks phase order, movement continuity, gate blocking
and sampled separation. The browser compares the full 20,000-float pose,
phase and contact trace, all ten metrics and 1,920,000 stereo samples.
In a paired run maximum trace difference was 1.91e-6 and maximum PCM
difference was 2.99e-8. Rendering the native trace through the browser
mixer matched exactly. Browser playback is checked through seeking and
remixing, without physical speaker verification.

## Dependencies

The demo consumes existing bindings without modifying the physics backend.
See [Rapier 0.22.0](../../backends/physics-rapier/reuse.json),
[Recast and Detour 1.6.0](../../packages/nav/reuse.json),
[recast-navigation-js 0.44.0](../../backends/nav-web/reuse.json) and the
[Blood and Bloodshot audio provenance](../../packages/audio/reuse.json)
for pinned versions, upstream files and licensing.
