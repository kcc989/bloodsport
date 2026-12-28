# Glider

The application owns two 120-tick scenarios. A ball slides under gravity.
In **Land** the body stays on the ground. In **Relaunch** the application
checks for ground contact at tick 60 and changes its velocity. The body
sets the base of a triangle. A one-bone Bloodshot clip moves its tip.
One call produces all the draw records for a scenario. The browser lets
you scrub them or play at 60 frames per second.

## Build an external application

Use the [Linux host prerequisites](../../docs/VALIDATION.md#reproduce-the-manual-suite)
including the Rust WASM target and the verified wgpu-native prefix.
From the repository root run the following in one shell.

```sh
export PATH="$PWD/.tools/blood:$PATH"
export WGPU_HOME="$PWD/.tools/wgpu-v29.0.1.1"
work=$(mktemp -d)
python3 scripts/sdk.py "$work/kit.tar.gz" --with-hosts
timeout 420s python3 scripts/conformance/build.py examples/glider "$work/glider" --archive "$work/kit.tar.gz"
timeout 120s python3 scripts/conformance/check.py "$work/glider"
python3 -m http.server 8000 --bind 127.0.0.1 --directory "$work/glider/web"
```

Open http://127.0.0.1:8000/ in a WebGPU browser. The checker uses a
separate ephemeral server and requires Playwright, Pillow and Chromium.
Set `CHROMIUM` for a different Chromium executable. Select a Vulkan ICD
suitable for the machine. The native path renders offscreen.

The build installs only physics, animation and graphics plus the transitive
Bloodshot package. It checks both app manifests, builds the locked solver
from the installed Rust sources and returns a standalone project with
`libtrace.so`, `trace.h`, `capture`, `sdk/sdk.lock.json` and the web bundle.
Only serve the web subdirectory. The project is for trusted local evaluation.
Original SDK distribution terms remain undecided.

## Compare a second application

Reuse the archive to build a graphics-only application. This path uses no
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
