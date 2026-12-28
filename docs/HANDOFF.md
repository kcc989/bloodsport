# Integration handoff

The tested source is [646427d](https://github.com/kcc989/bloodsport/commit/646427d70d5c53ce9cbfa0c6ced8f7d06569061c),
the merge of #526. It includes the final [physics](../examples/physics/quickstart/CADENCE.md),
[asset](../examples/assets/import/MODELS.md), [recorder](../tools/cli/recording),
[graphics](../examples/draw/GALLERY.md), [platform](../examples/platform-runner/external),
[navigation](../examples/nav) and [audio](../examples/audio) guides.
The handoff changes only this page and the [validation log](VALIDATION.md).

## First run

Start in a clean checkout on Linux x86-64. Install the [build prerequisites](../README.md#run-the-first-example).
The first command verifies Blood 0.0.25. Expect `Bloodsport frame 15/60 = 0.25`
from the first app. Each of the next two programs builds in isolation.

```sh
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
blood run hello.main
examples/audio/run.sh --first
examples/nav/run.sh --first
```

Use the [quickstart](QUICKSTART.md) for an editable project.
The application owns time, state and publication policy. It can
[select packages](SDK.md#select-packages) without adopting an ECS.

## Integration results

| Run at `646427d` on Debian 13 x86-64 | Observed result |
| --- | --- |
| Full Linux and Chromium suite | 333 core and 429 final workspace tests passed in 14 min 48 s. Both physics targets passed 10,000 paired steps. |
| Independent Causeway install | 165 Blood tests passed. Linux and Chromium reproduced four traces over 400 measured trips each. The source audit passed after the run. |

Use the [manual suite setup](VALIDATION.md#reproduce-the-manual-suite)
with Chromium, SwiftShader, Rust and wgpu-native. The second check uses
a new directory and requires WebAssembly Promise Integration.

```sh
BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh
lab=$(mktemp -d)
scripts/conformance/causeway/install.sh "$lab/trip" --web
python3 "$lab/trip/browser.py" --overlap 400 > "$lab/trip/paired.json"
python3 scripts/sdk.py "$lab/trip/kit.tar.gz" --audit "$lab/trip/sdk" \
  --package physics --package bloodsport.nav --package assets --package nav_web \
  | cmp - "$lab/trip/after.json"
```

[Causeway](../scripts/conformance/causeway#overlap-delivery-with-simulation)
crossed a tile boundary at tick 121 while waiting for data. Only verified
bytes changed speed at tick 240. Corrupt, missing and late replies
reproduced the same fallback trace. Publication is final.

Each host advanced 401,900 measured ticks with zero unexpected deadline
misses. Paced trip p95 was 65.37 ms on Linux and 242.60 ms in Chromium.
Linux calling-thread CPU p95 was 23.08 ms. Scheduled Chromium yields took
150 ms at p95. These numbers include different host work.

Across 17 samples, process RSS on Linux rose 80 KiB. Collected browser
JS heap rose 139,064 bytes with fixed WASM buffer sizes. These short
runs cannot rule out longer-term growth.

## Benchmark and open targets

[Crossing](../scripts/conformance/crowd#one-command-comparison) combines
50 animated instances with 50 dynamic bodies. After the [Linux setup](../scripts/conformance/crowd#reproduce-on-linux),
run this short software comparison in a new destination.

```sh
python3 scripts/conformance/crowd/suite.py ../handoff-reference --quality reference
```

On `646427d`, all four strategies matched both captured frames and the
final solver save. With 12 measured frames per mode at 1440p, browser
simulation p95 ranged from 2.26 to 37.24 ms. Synchronized p95 ranged
from 1,622 to 4,242 ms. SwiftShader missed 60 Hz in every mode. This
low-priority run shared the CPU with integration tests. It checks
functional parity and cannot reliably rank the strategies.

The Apple path is unverified. Follow the [hardware setup](../scripts/conformance/crowd#apple-silicon-hardware-run)
on Apple Silicon with local Chrome and timestamp queries, then run

```sh
scripts/conformance/crowd/apple.sh ../crossing-apple reference
```

Review `summary.md` for 600 measured frames per mode. Compare simulation
with the 4 ms p95 target. GPU passes can overlap CPU work. Synchronized
time includes readback and cannot establish display cadence.

* Measure 1440p presentation on M4 Pro against 16.67 ms p95, physical input
  feedback within two display frames and capture at 30 or 60 distinct FPS.
* [Footwork](../scripts/conformance/steps) misses the 3 cm planted-foot
  target on its full stress trace. Verify attachment error and motion on
  representative clips.
* Causeway still loads all source geometry before travel. Test bounded
  geometry delivery and seam contacts. The successful trip lost contact
  for up to 11 ticks despite continued route progress.

See the [acceptance matrix](VALIDATION.md#which-evidence-applies-to-a-release)
for individual limitations. The source kits are for local development.
Original SDK licensing remains undecided.
