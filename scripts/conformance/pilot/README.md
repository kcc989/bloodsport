# Pilot

Pilot compares direct movement with local avoidance around a single post.
Its [Blood loop](main.blood) owns two spheres and a 60 Hz clock. Navigation
suggests an XZ velocity. The application passes that velocity to Rapier,
integrates one step and records position and contact status. The direct
case bypasses steering. Each run creates and closes a fresh solver.

The app selects `bloodsport.nav`, which brings `bnav`, and `physics`. No graphics,
input, animation, world or framework package is required. The page plots
already recorded points and lets you inspect individual steps. It does
not run a separate simulation.

## Run an external build

Use the [Linux tools](../../../docs/VALIDATION.md#reproduce-the-manual-suite)
including Blood on PATH, Git, Rust with wasm32-unknown-unknown,
Python Playwright and Chromium. This check needs no WebGPU or SDL.

```sh
export PATH="$PWD/.tools/blood:$PATH"
work=$(mktemp -d)
python3 scripts/sdk.py "$work/host.tar.gz" --with-hosts
timeout 480s python3 scripts/conformance/build.py scripts/conformance/pilot "$work/client" --archive "$work/host.tar.gz"
timeout 60s python3 scripts/conformance/pilot/check.py "$work/client"
python3 -m http.server 8000 --bind 127.0.0.1 --directory "$work/client/web"
```

Open http://127.0.0.1:8000 and rewind the trace. The checker runs its own
loopback server. It writes `report.json` and `traces.png` in the client
directory. The native library and generated C header are there too.

## Host composition

The installer selects both packages explicitly, audits the archive and
writes the application's workspace. Inspect the installed `sdk.lock.json`
for adapter paths and hashes. For manual builds pass
`--package bloodsport.nav --package physics` to `scripts/sdk.py --install`
with the archive path and a fresh destination.

Navigation is Blood code and needs no build step of its own. Build Rapier
with its included Cargo.lock. This needs network access or an existing cache.

On Linux the caller links the solver archive using [package.blood](package.blood).
For WASM the builder temporarily selects [package.web](package.web), then
restores the native manifest. The browser module imports only solver exports.
The solver owns separate memory.

## Contract

Check the upper 16 bits of `pilot_abi()` for major 1. Call
`pilot_run(output, float_capacity, mode)` with 540 writable f32 values
and mode 0 (direct) or 1 (steered). The result is 180 steps of three
floats each, X, Z and a 0/1 contact flag. A short buffer or invalid mode
returns zero without writing. Discard output on any failure.

The checker verifies guard bytes, repeated runs, exact contact flags,
positive steered clearance and cross-target error at most 0.001 per float.
The experiment compares observations under this workload. It does not
promise identical solver state or checkpoints on other platforms.

The [recorded run](report.json) used the SDK and consumer from
`10376ee999386d33fd777a4ad5272961b45ff722` on Linux x86-64 and Chromium
156.0.8078.79, before navigation moved to Blood. The direct path had 45 contact steps.
Steering finished with no contact and 0.101 m minimum surface separation.
All positions and flags matched between targets in those two traces.
