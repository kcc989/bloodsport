# Build your first independent project

Choose one path. Each creates an editable project outside the checkout.
Your code controls time, state and updates. You can use any of these
packages without adopting the sample's rules or an ECS.

| What do you want to try? | Install these roots | What you can check |
| --- | --- | --- |
| [Minimal app](#minimal-app) | `bs_clock` | Change one input and rebuild a native binary |
| [Replay a bug](#replay-a-bug) | `bs_replay`, `bs_inspector` | Identify the exact tick and affected observations |
| [Stream a route](#stream-a-route) | `physics`, `bloodsport.nav`, `assets` | Change a live speed setting while moving a body over two resident tiles |
| [Imported materials](#imported-materials) | `assets`, `gfx` with `lit` | Compare a CPU reference with two graphics hosts, without Rust |
| [Full sample](#full-sample) | `input`, `physics`, `assets`, `animation`, `bloodsport.audio`, `gfx` with `commands` and `outline` | Play a skinned clip and compare jump timing, captures and sound |

## Set up once

Use Bash on Linux x86-64 with Git, curl, tar, shasum, GNU coreutils,
build-essential, Clang and LLD 19 and Python 3.10+. See the
[Debian package list](VALIDATION.md#reproduce-the-manual-suite).
From the repository root, keep this shell open for the remaining commands.
The examples use a temporary directory. For a lasting project, set `lab`
to an empty directory outside the checkout instead.

```sh
export PATH="/usr/lib/llvm-19/bin:$PWD/.tools/blood:$PATH"
scripts/bootstrap.sh
lab=$(mktemp -d)
echo "$lab"
cli="$PWD/tools/cli/bloodsport"
```

Bootstrap checks the Blood 0.0.25 download. The kit builder reads
committed Git sources. Each install selects a subset of the archive
and records its dependencies in `sdk/sdk.lock.json`. Edit the application
files and leave `sdk/` intact. These local kits are for development.
See [package selection and host requirements](SDK.md#select-packages)
for other combinations.

## Minimal app

The minimal and replay templates use optional helper packages, included
by `--with-extras`. Neither needs a browser, Rust, SDL or GPU.

```sh
python3 scripts/sdk.py "$lab/kit.tar.gz" --with-extras
"$cli" new "$lab/clock" --template minimal --kit "$lab/kit.tar.gz"
(
  cd "$lab/clock" || exit
  blood check && blood test app && blood run starter.main &&
    blood build starter.main -o counter && ./counter
)
```

Both runs print `ticks=2`. Open `$lab/clock/app/main.blood`. The app
chooses a 16 ms step and a limit of four ticks. Change the elapsed
time passed by `main` from 32 to 48 ms, keeping the tests intact.

```sh
sed -i 's/ticks(32)}/ticks(48)}/' "$lab/clock/app/main.blood"
(cd "$lab/clock" && blood test app && blood build starter.main -o revised && ./revised)
python3 scripts/sdk.py "$lab/kit.tar.gz" --audit "$lab/clock/sdk" \
  --package bs_clock > "$lab/clock-audit.json"
```

Expect `ticks=3`. The audit compares the installed SDK with the archive.
It ignores your application edits. You can keep using Blood in that
directory without invoking the CLI.

## Replay a bug

Use the archive from the minimal app, or run just its first command.
This separate queue releases jobs as soon as their deadlines arrive.
Record its commands and resume from the checkpoint preceding tick 1.

```sh
"$cli" new "$lab/queue" --template observable --kit "$lab/kit.tar.gz"
"$cli" run --project "$lab/queue" --isolated --record "$lab/trace.json"
"$cli" replay "$lab/trace.json" --project "$lab/queue" --isolated --from-tick 1
```

In this fresh sample only, change the comparison so jobs due exactly
now stay pending. The following replay **should exit with status 1**.

```sh
cp "$lab/queue/app/main.blood" "$lab/original.blood"
sed -i 's/due <= queue.now { released/due < queue.now { released/' "$lab/queue/app/main.blood"
if "$cli" --diagnostics "$lab/divergence.json" replay "$lab/trace.json" \
  --project "$lab/queue" --isolated --from-tick 1; then
  echo "Expected replay divergence" >&2
fi
cat "$lab/divergence.json"
```

Look for `replay_diverged` and `state_hash` at tick 2. Both
`queue.pending` and `queue.released` changed. Restore the original
comparison and verify all three resumed ticks against the same trace.

```sh
cp "$lab/original.blood" "$lab/queue/app/main.blood"
"$cli" replay "$lab/trace.json" --project "$lab/queue" --isolated --from-tick 1
python3 scripts/sdk.py "$lab/kit.tar.gz" --audit "$lab/queue/sdk" \
  --package bs_replay --package bs_inspector > "$lab/queue-audit.json"
```

For interactive breakpoints and filtered observations, try
[debugging Night Rail](../tools/cli/rail/DEBUG.md).

## Stream a route

[Causeway](../scripts/conformance/causeway) runs without a graphics host.
Install Rust with Cargo and a C++17 compiler. The first build fetches
Recast and locked Cargo dependencies. From the setup shell, run

```sh
scripts/conformance/causeway/install.sh "$lab/causeway"
python3 "$lab/causeway/run.py" --chunk 1 --substeps 4 --trace "$lab/trip.csv"
```

The application replaces a two-tile window six times. Look for
`replacement_tick` 47 with one byte delivered per tick instead of 43 with
two. Inspect `contact` in the CSV separately from forward progress. The ball
can briefly leave the deck at a seam. To test refusal, run
`python3 "$lab/causeway/run.py" --changes 1`. Expect exit 2 after the
application verifies the old route and removes the staged body.

To compare the same loop in Chromium, add the
[optional browser dependencies](../scripts/conformance/causeway#compare-with-chromium).
Use a new project and keep the JSON report.

```sh
scripts/conformance/causeway/install.sh "$lab/paired" --web
python3 "$lab/paired/browser.py" --soak 100 > "$lab/paired/soak.json"
```

To keep stepping during local asset delivery, run
`python3 "$lab/paired/browser.py" --overlap 40`. The
[overlap test](../scripts/conformance/causeway#overlap-delivery-with-simulation)
checks the same publication deadline on both hosts, including bad digests,
missing files and late replies.

## Graphics prerequisites

For either graphics path add unzip, the Vulkan loader and a Vulkan ICD,
Chromium at `/usr/bin/chromium`, and **Python 3.11+** for the pinned
Pillow and NumPy wheels.
Both launchers can build the pinned bgpu 0.1.4 native graphics library.
The full sample also needs Cargo and Rust with the
`wasm32-unknown-unknown` target.

```sh
python3 -m venv "$lab/venv"
source "$lab/venv/bin/activate"
python3 -m pip install Pillow==13.0.0 numpy==2.3.5 playwright==1.62.0
```

## Imported materials

```sh
scripts/conformance/materials.sh "$lab/paint"
```

Inspect `$lab/paint/target/materials.png`. The launcher stages the
[paint application](../examples/assets/README.md#shading-imported-material-ranges),
builds native and WASM Blood libraries and checks the installed lit
adapter against hash-verified Khronos samples. The third row tests
[packing occlusion, roughness and metallic channels](../packages/assets/TEXTURES.md#packed-ambient-occlusion).
The fourth row turns the mesh around to expose backface culling.
The only additional package is `bloodshot`. To rerun after editing the staged application,
use the installed native library prefix and the same Python environment.

```sh
export WGPU_HOME="${WGPU_HOME:-$PWD/.tools/bgpu-v0.1.4}"
"$lab/paint/build.sh"
```

For [alpha cutouts](../examples/assets/README.md#directional-alpha-cutouts),
use the same package selection in a separate directory.

```sh
scripts/conformance/materials.sh "$lab/mask" --mask
```

Compare camera and shadow coverage in `$lab/mask/target/cutout.png`.
The lower six panels add a moving spotlight.
This uses the sample texture on a diagnostic card. It checks opaque and
masked materials and rejects blended ones.

## Full sample

With rustup available, install the Rust target and build
[Afterglow](../scripts/conformance/studio). Allow time for the first
Cargo build and the [CC0 Knight download](../examples/rig-view/CHARACTER.md).

```sh
rustup target add wasm32-unknown-unknown
scripts/conformance/studio/install.sh "$lab/studio"
```

Compare `native-1.png` with `browser-1.png` in the new project.
Inspect `report.json` for the motion and audio comparisons. To try
the controls, serve only the web directory.

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory "$lab/studio/web"
```

Open http://127.0.0.1:8000/ in a WebGPU browser. Click **Replay** to
enable audio, compare **Late** and **No jump**, then scrub tick 28 and
toggle the outline. Stop the server with Ctrl+C. Try the
[one-line sunlight edit](../scripts/conformance/studio/README.md#change-the-application)
to change the picture without changing the motion or sound.

The viewer replays prepared motion. A ball collides with the stage and
the running clip continues through the jump. Native checks use offscreen
rendering and PCM samples. The [recorded runs](VALIDATION.md#recorded-runs)
used software graphics. They establish neither hardware frame rates nor
physical audio output, macOS compatibility or per-foot collision.

## Measure a combined scene

For a separate 50-character, 50-body workload, follow the
[Crossing prerequisites](../scripts/conformance/crowd#reproduce-on-linux)
and run `python3 scripts/conformance/crowd/suite.py "$lab/crossing"`.
The short Linux run checks state and captures on SwiftShader. For physical
Apple Silicon, use the [hardware setup](../scripts/conformance/crowd#apple-silicon-hardware-run)
and `scripts/conformance/crowd/apple.sh ../crossing-apple reference`
on that machine. The reference profile requests 600 measured frames per
mode at 1440p. Read simulation and GPU pass timings separately in
`summary.md`. The synchronized time includes readback and cannot establish
display cadence.
