# Build Relay outside the repository

This walkthrough installs selected SDK packages and copies the existing
[Relay](../../../examples/relay) application to a new directory. You can
edit its rules and rebuild there. It uses no optional world, scheduler,
inspector, action or replay library.

Use Linux x86-64, Git, curl, tar, sha256sum, a C toolchain, Python 3.12,
Node 22 or newer with npm, Rust via rustup, and Chromium with SwiftShader.
See [Linux setup](../../../docs/VALIDATION.md#reproduce-the-manual-suite)
for Blood and Chromium dependencies. No SDL, native wgpu or external models
are required. Run these commands in a clean checkout. They download pinned
build inputs. Choose a fresh project directory each time.

```sh
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
rustup target add wasm32-unknown-unknown
python3 -m venv .tools/relay-venv
source .tools/relay-venv/bin/activate
python3 -m pip install Pillow==13.0.0 playwright==1.62.0
export CHROMIUM=/usr/bin/chromium
export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
project=$(mktemp -d)/relay
scripts/conformance/relay/install.sh "$project"
cd "$project"
cat target/relay/abi.json
python3 -m http.server 8080 --bind 127.0.0.1 --directory target/relay/web
```

Open [the local app](http://127.0.0.1:8080/) in a WebGPU-enabled browser.
Start with Space, enable sound and jump with J at the red strip. Space also
pauses. The automated test already used headless Chromium, checked cue
starts, compared screenshots and verified cleanup. Stop the server with
Ctrl+C before rebuilding.

## Change the application

* Edit `app/mission.blood` to change the route rules, jump or body setup.
  The application stores its own state in five words. The solver owns
  physics resources. The navigation instance is independent of both.
* Edit `examples/relay/app.js` to change keyboard and touch bindings, the
  animation callback, fixed-step budget and audio cues. The robot is made
  locally by `fixture.py`.
* Run `./build.sh` and `python3 examples/relay/check_web.py` from the
  project. These commands use the local SDK. Keep the toolchain on PATH.
  If you change application behavior, update the corresponding test.

## What the checks cover

`audit.json` lists every package, grant, host source and archive digest.
The selected audio packages declare filesystem access for file loading.
Relay uses their browser output module. Its application WASM imports only
six solver functions. The builder checks their names and signatures via
direct WASM linking, rejects a deliberately incompatible binding and
requires Relay ABI 1.0. It matches the navigation module's import names
to the actual JS host. The route test exercises that host at runtime.
The JS boundary has no static parameter-type check.

`sdk/` contains sources and notices. Cargo builds outside that directory.
The web folder uses npm's locked Recast 0.44.0 dependencies with scripts
disabled. The generated directory is a local evaluation workspace. Keep
the notices and review all licenses before any redistribution. These tests
do not measure acoustic output, physical GPU speed or presentation latency.

## Dense contact benchmark

After the setup above, request the optional benchmark during installation
or run it directly from an existing generated project.

```sh
# In the source checkout with the prerequisites above
scripts/conformance/relay/install.sh ../my-lab --pressure
cd ../my-lab
# Repeat as needed without the checkout
python3 examples/relay/pressure.py
```

Inspect `target/relay/pressure.json` and both `pressure-*.png` captures.
Serve the same directory as Relay and open `/pressure.html` to run manually.
Space starts a pass, left and right orbit the camera, and a second pass
checks the simulation digest. The page renders the cue mix offline and
stays silent. Use Relay's sound button for real-time playback.

* Edit `examples/relay/pressure.js` to change steering or presentation.
  The browser owns the loop. A six-corner Recast route supplies one moving
  target. Fifty 0.21 m Rapier spheres converge on it at 60 fixed ticks per
  simulated second. Five break away and jump at tick 20. This intentionally
  stresses contacts and allows overlap of the rendered arms. It does not
  model crowd avoidance or test individual route completion.
* Each tick gathers 13 floats per actor via the installed
  [solver ABI](../../../packages/physics/GATHER.md), checks 1,225 dynamic
  pairs and 50 floor pairs, and skins 50 locally generated robots on CPU.
  `app/support.blood` uses `animation.contact_fade` to move the lowest sole
  vertex onto the floor over 100 ms. The test checks fully supported sole
  heights, five releases and five re-acquisitions. Horizontal foot slip,
  articulated leg IK and uneven surfaces remain untested.
* A batch of support acquisitions schedules one impulse via the audio
  adapter. The test checks samples at the intended times after rendering
  offline at 48 kHz. Scheduling and rendering are separate. The second run
  changes the camera via a keyboard event. It must produce different RGB
  pixels and identical SHA-256 over all ticks of actor poses, velocities,
  floor flags, dynamic pair counts and acquisition counts. Solver handles
  are excluded. This checks same-browser replay, with no cross-CPU guarantee.
* Browser timestamps in milliseconds measure steering, stepping and gather
  together, then pair queries, CPU skinning with support, cue scheduling,
  submission including receiver and camera updates, and queue completion.
  The synchronized frame spans these phases. It excludes startup, route
  bake, offline audio rendering, trace checks and a final capture submission.
  Queue waits include browser overhead. Small stages can round to zero.
  Twelve warmup ticks precede 60 samples at 640×360 with a 256² shadow map.
  p95 uses nearest rank. Timing is diagnostic and machine dependent.
* The harness reuses the WASM instances across worlds, rejects stale gather
  and world handles, and counts explicit WebGPU buffer and texture destroys.
  It checks WASM memory sizes after warmup and allows first-run solver growth.
  This does not measure allocations inside existing pages, JS garbage,
  driver memory or physical audio and display latency.

### Linux software reference

At `7aa52318916c5ba7d635af0ffeab30052ad1c232` on main base
`1af2c1dae34f38776c15e1954dffe34bd0ab43c5`, a fresh external install
with a space in the directory name passed both tests on Linux x86-64 and
Chromium 156.0.8078.79 with SwiftShader. The source archive digest was
`7270c3eeb448a97d6c044c0161763680c49994a4cc330ca7adf45c9d8ca5ed84`.
Both runs yielded trace `1acb91603b8bfaa40fed06a62f1634c415b7daad495b3a7371c525b4e44cf956`.

| p95 ms | First | Replay with camera turned |
| --- | ---: | ---: |
| Steering, physics and readback | 6.4 | 1.4 |
| Pair audit | 0.7 | 0.3 |
| Skinning and support | 1.4 | 0.6 |
| Cue scheduling | 0.0 | 0.0 |
| Submission | 4.0 | 1.1 |
| Queue wait | 128.7 | 92.0 |
| Synchronized frame | 130.3 | 93.5 |

Measured ticks had 80–107 active dynamic pairs and 45–50 planted robots
with zero measured fully planted vertical error. The two cues at ticks 0
and 42 produced samples 1.0 and 0.5. Both runs explicitly destroyed three
buffers and three textures each. The solver grew 192 KiB after warmup on
the first pass and zero on replay. The application grew zero in both windows.

Both passes missed 16.67 ms. These are noisy, sequential software runs with
different views and warm state. No speedup can be attributed to camera angle.
The separate [200-body Crossing comparison](../crowd) also found that
lower-rate distant animation changed pixels and raised synchronized p95
from 968.270 to 1087.545 ms on SwiftShader. Pressure keeps full-rate poses.
Its workload and resolution differ from Crossing. Neither tests a physical GPU.
