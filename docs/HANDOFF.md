# Integration handoff

The SDK is a set of opt-in libraries. An application supplies state, update
order, policy and host capabilities. Start with the [quickstart](QUICKSTART.md)
or inspect the [selection and grant rules](SDK.md#select-packages).

## Reproduce the checks

Use commit [472b774](https://github.com/kcc989/bloodsport/commit/472b774bad4295a92d4f08cc620433231b1422e4)
on Debian 13 x86-64 with the [manual suite prerequisites](VALIDATION.md#reproduce-the-manual-suite).
Both runs used this revision in separate clean worktrees. Later commits
on main need their own validation.

| Check | Observed result |
| --- | --- |
| Full native and Chromium integration | 333 core and 429 final workspace tests passed in one 734 s run. Both physics targets passed 10,000 paired replay steps. |
| Independent Causeway kit with `nav_web` | 165 Blood tests passed. Both hosts reproduced all four traces over 400 measured trips each. The installed kit passed its final audit. |

Run from the repository root. The full suite includes the default checks
and SDK archive tests.

```sh
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
blood run hello.main
BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh
```

For the independent application, set up the same tools and use a
Chromium version that implements WebAssembly Promise Integration.
The [paired recipe](../scripts/conformance/causeway#overlap-delivery-with-simulation)
explains receipt order, publication and memory sampling.

```sh
lab=$(mktemp -d)
scripts/conformance/causeway/install.sh "$lab/trip" --web
python3 "$lab/trip/browser.py" --overlap 400 > "$lab/trip/paired.json"
python3 scripts/sdk.py "$lab/trip/kit.tar.gz" --audit "$lab/trip/sdk" \
  --package physics --package bloodsport.nav --package assets --package nav_web \
  | cmp - "$lab/trip/after.json"
```

The paired workload compares the same application loop with native
file delivery and Chromium HTTP delivery. The ball crossed a tile boundary
at tick 121 while waiting for data. Only verified bytes changed the speed
at tick 240. A bad digest, a missing file and an overdue request produced
one identical fallback trace. Once an update is published the application
does not roll it back.

Each host advanced 401,900 measured ticks with no unexpected deadline
misses. Paced trip p95 was 74.81 ms on Linux and 227.70 ms in Chromium.
Calling-thread CPU p95 was 28.72 ms on Linux. Scheduled browser yields
took 152.80 ms at p95. These include test pacing and different host work.

Over 17 samples, Linux process RSS rose 80 KiB. Chromium's collected JS
heap rose 139,220 bytes and all three WASM buffer sizes stayed fixed.
Repeat over longer intervals to check for sustained growth.

## Measure the combined scene

[Crossing](../scripts/conformance/crowd#one-command-comparison) runs 50
animated instances and 50 physics bodies. For a short Linux software
comparison, follow its [Linux setup](../scripts/conformance/crowd#reproduce-on-linux)
and choose a new directory.

```sh
python3 scripts/conformance/crowd/suite.py ../handoff-reference --quality reference
```

On [472b774](https://github.com/kcc989/bloodsport/commit/472b774bad4295a92d4f08cc620433231b1422e4)
all four modes matched both captures and final solver bytes. Across
12 measured frames per mode at 1440p, browser simulation p95 ranged
from 1.60 to 3.01 ms. Synchronized p95 ranged from 860 to 1,156 ms on
SwiftShader. The software run missed 60 Hz. The sample is too short
for a sustained performance claim.

On an Apple Silicon machine, follow the [Apple setup](../scripts/conformance/crowd#apple-silicon-hardware-run)
and run from a native arm64 shell with a new destination.

```sh
scripts/conformance/crowd/apple.sh ../crossing-apple reference
```

Inspect `summary.md` in the output directory. Compare simulation with
the 4 ms target and review pass timings separately. Synchronized time
includes timestamp readback. It cannot establish display FPS. The Apple
command requests 600 measured frames per mode and remains unverified
on macOS.

## What remains

* [Causeway](../scripts/conformance/causeway) overlaps pace delivery with
  simulation. Try the same workload with asynchronous geometry loading
  and bounded source residency. Check deck contacts separately from route
  continuity. The successful trip lost contact for up to 11 ticks.
* [Footwork](../scripts/conformance/steps) still misses the 3 cm planted-foot
  target on the full stress trace. Verify attachment accuracy and motion
  quality on representative clips before relying on the correction.
* Linux rendering used software Vulkan and Chromium SwiftShader.
  Measure M4 Pro presentation at 1440p against the 16.67 ms p95 target.
  Physical input within two display frames and sustained capture of
  30 or 60 distinct frames per second remain unverified.
* Use the [acceptance matrix](VALIDATION.md#which-evidence-applies-to-a-release)
  for per-fixture limits. Source kits are for local development. Original
  SDK licensing is undecided.
