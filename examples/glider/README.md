# Glider

The application owns two 120-tick scenarios. A ball slides under gravity.
In **Land** the body stays on the ground. In **Relaunch** the application
checks for ground contact at tick 60 and changes its velocity. The body
sets the base of a triangle. A one-bone Bloodshot clip moves its tip.
One call produces all the draw records for a scenario. The browser lets
you scrub them or play at 60 frames per second.

## Build, test and capture in one command

On Linux x86-64, install Git, curl, tar, unzip, shasum, coreutils, Clang
and LLD 19, the Vulkan loader, Chromium, Rust with the
`wasm32-unknown-unknown` target and Python with Pillow and Playwright.
See [tested versions and installation commands](../../docs/VALIDATION.md#reproduce-the-manual-suite).
Glider needs neither SDL nor Node. From the checkout root, choose a new
directory outside the repository and run

```sh
examples/glider/run.sh ../my-glider
```

The launcher installs the pinned Blood compiler and wgpu-native under
`.tools/` on first use if absent. Set `WGPU_HOME` to reuse an existing
Linux wgpu-native installation. Set `CHROMIUM` if Chromium lives outside
`/usr/bin/chromium`. Without an explicit Vulkan driver selection the
launcher uses Chromium's SwiftShader ICD when present. Cargo fetches the
locked Rapier dependencies on first use.

The launcher builds both targets, tests the rules, runs the installed
checker, then closes the temporary browser and server. Compare the four
PNGs with `../my-glider/report.json` and inspect the dependencies in
`../my-glider/sdk/sdk.lock.json`. To play the result, serve only its web
directory.

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory ../my-glider/web
```

Open http://127.0.0.1:8000/ and stop the server before rebuilding.
To [change the relaunch](#change-the-relaunch) directly, use these paths
in the editing shell. Keep any existing Vulkan driver override.

```sh
project=$(realpath ../my-glider)
export PATH="$PWD/.tools/blood:$PATH"
export WGPU_HOME=${WGPU_HOME:-"$PWD/.tools/wgpu-v29.0.1.1"}
```

## Build an external application

Use the [Linux host prerequisites](../../docs/VALIDATION.md#reproduce-the-manual-suite)
including the Rust WASM target and the verified wgpu-native prefix.
From the repository root run the following in one shell.

```sh
export PATH="$PWD/.tools/blood:$PATH"
export WGPU_HOME="$PWD/.tools/wgpu-v29.0.1.1"
work=$(mktemp -d)
project="$work/glider"
python3 scripts/sdk.py "$work/kit.tar.gz" --with-hosts
timeout 420s python3 scripts/conformance/build.py examples/glider "$work/glider" --archive "$work/kit.tar.gz"
(cd "$project" && blood test app && timeout 120s python3 check.py .)
python3 -m http.server 8000 --bind 127.0.0.1 --directory "$work/glider/web"
```

Open http://127.0.0.1:8000/ in a WebGPU browser. The checker uses a
separate ephemeral server and requires Playwright, Pillow and Chromium.
Set `CHROMIUM` for a different Chromium executable. Select a Vulkan ICD
suitable for the machine. The native path renders offscreen.

The build selects physics, animation and graphics with the triangle
adapter. Animation pulls in Bloodshot. Glider also declares Bloodshot
directly for its bone and pose types. It checks both app manifests, builds the locked solver
from the installed Rust sources and returns a standalone project with
`libtrace.so`, `trace.h`, `capture`, `sdk/sdk.lock.json` and the web bundle.
Only serve the web subdirectory. The project is for trusted local evaluation.
Original SDK distribution terms remain undecided.

## Change the relaunch

Keep the same shell and toolchain. Stop the server first. The generated
project contains both package manifests and a copy of the checker. The
following subshell runs entirely outside the checkout. It changes the
horizontal speed after contact while keeping vertical motion unchanged.

```sh
(
  set -e
  cd "$project"
  cp browser-1.png before.png
  sed -i 's/x: 2.5, y: 5.5/x: 3.0, y: 5.5/' app/main.blood
  python3 rebuild.py
  blood test app
  python3 check.py .
  python3 - <<'PYTHON'
from PIL import Image, ImageChops
before = Image.open("before.png").convert("RGB")
after = Image.open("browser-1.png").convert("RGB")
if not ImageChops.difference(before, after).getbbox():
    raise SystemExit("relaunch capture did not change")
print("Relaunch changed at tick 90")
PYTHON
)
```

The [application](main.blood) chooses a 60 Hz step and changes velocity
only on contact at tick 60. The [host tests](host_tests.blood.in) are installed as `app/host_tests.blood`
when the solver is available. They check the trajectory before and after
the branch and reject invalid scenarios and short buffers. The checker
runs both scenarios twice per host, compares all 240 packets and saves
`native-0.png` and `browser-0.png` for Land and the `-1.png` pair for
Relaunch. Inspect `report.json` for the SDK revision, build hashes, adapters
and maximum channel error. The revision identifies the SDK only. Keep your
own changes to `app/` under version control.

`rebuild.py` verifies the SDK checksums and rebuilds the locked Rust
solver and both Blood targets. It uses the installed package selection.
For new dependencies, return to the installer with the revised application
and a new destination. The WASM build uses `app/package.web` in a temporary copy of the
workspace. Your native manifest stays in place.

## Compare a second application

Reuse the archive to build a graphics-only application. After the one-command
install use `work="$project"` for this step, as its archive is stored directly
beside the installed app. This path uses no
solver, Rust compilation, animation package or shared world.

```sh
python3 scripts/conformance/build.py scripts/conformance/minimal "$work/sweep" --archive "$work/kit.tar.gz"
python3 scripts/conformance/check.py "$work/sweep"
```

See the [trace contract](../../scripts/conformance/README.md) to adapt an
independent application. The SDK has no dependency on either fixture.

## Recorded results

The [Glider](evidence/glider.json) and [Sweep](evidence/sweep.json) reports
used one SDK archive from commit `2f07a929291612c765923062d9ec8cb4821dfb0a`
and the application and harness sources in this example change. On Debian
13 x86-64 with Blood 0.0.25, Rust 1.101.0, Clang 19, wgpu-native 29.0.1.1
and Chromium 156.0.8078.79, the three trace digests matched across all
300 packets. The three selected GPU frames matched exactly.
Both paths used SwiftShader. These results do not establish hardware
throughput or guarantee exact floating-point agreement on other machines.
