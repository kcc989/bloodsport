# Native and browser triangle conformance

[Build and run both consumers](../../examples/glider/README.md) from one
local source kit. To test another trusted app, supply its directory as
the first argument to `build.py`. Use a new directory as the second
argument. Omitting `--archive` packs the SDK from committed HEAD.
Application sources come from the supplied directory, including local edits.

The [minimal fixture](minimal) shows the input format. Provide top-level
Blood files with a package manifest, an optional `package.web` for WASM
linker flags, and `conformance.json`. Use a package name distinct from
the SDK packages. The list of selected public packages must include
`gfx` and be declared directly by the app. Only select `physics` when
needed. Its manifest must allow FFI. The builder checks both target
graphs against the installed lock with the Blood CLI.

## Application adapter

- Export `trace_abi() -> u32`. The upper 16 bits must be 1. The low
  16 bits are the minor revision, currently 0.
- Export `trace_run(mut output: [gfx.Triangle], scenario: u32) -> u32`.
  The host owns the slice and passes capacity in **records**. Use the
  generated C header on Linux. In WASM the pointer and length are i32
  values in application memory. Do not hold the slice beyond the call.
- Produce exactly `frames` records (1–4096). Return the count on success.
  The scenario index starts at zero and follows the order in the JSON.
  Reject an unknown scenario or short buffer with zero and no writes.
  Reset state on each run and free any host resources before return.
- Use the [graphics contract](../../packages/gfx/lib.blood) at 640×400.
  Each 64-byte record contains six pixel coordinates, twelve half-precision
  color channels and four reserved words. The application chooses its clock,
  data and simulation. The viewer replays the resulting packets at 60 Hz.
- Each of 1–32 scenarios provides a label, one zero-based capture tick
  and an `expect` array of `[tick, coordinate, minimum, maximum]` inclusive
  bounds. Coordinate 0 is vertex 0 X, 1 is vertex 0 Y, through vertex 2 Y
  at index 5. Use these assertions to catch mistakes shared by both builds.

## Evidence and limits

The checker rejects short-buffer writes, invalid scenarios, unexpected
counts, nonfinite coordinates, changed guard bytes and nonrepeatable draws.
It compares every native and WASM coordinate to 0.001 pixels, checks
color and reserved bytes exactly, then compares one actual render per
scenario to one RGB level. A capture must have more than 16 distinct
colors. The provided fixtures use interpolated colors. Native rendering
uses the installed wgpu-native pass and the browser uses WebGPU. The
check also drives playback and verifies its final frame.

A passing run writes `report.json` with SDK revision, archive digest,
artifact hashes, adapters, packet hashes and errors plus per-scenario PNGs.
Use a fresh output directory for each build. The checks validate this
triangle ABI. They do not establish parity for arbitrary shaders, multi-pass
scenes, frame timing, device recovery, audio or cross-platform solver saves.
The host invokes trusted local binaries. Source hashes identify inputs
and detect changes but provide no publisher authentication.
