# Bloodsport

A composable game-engine SDK for Blood. Applications own the world, rules,
clock and update loop. Each package should work without a required renderer,
ECS or host framework.

This is an early feasibility build. The [specification](docs/SPEC.md) describes
the intended SDK. See the [integration contract](docs/INTEGRATION.md) for package paths, host ABI rules and independent checks. The [reuse ledger](docs/REUSE.md) records upstream sources.

**Only want to use it?** [Install a release](docs/SDK.md#install-a-release). It needs no checkout.

**Building your own project?** Follow the [independent quickstart](docs/QUICKSTART.md)
to edit a one-package clock app, find a replay mismatch or build a lit,
animated scene with physics and audio. The commands below run in this checkout.

## Run the first example

Use Linux x86-64 with Git, Bash, curl, tar, shasum, patch, Clang 19, LLD
and Python 3.10+. For the full default checks also install Node.js 22 or newer. From the repository root run

```sh
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
blood run hello.main
```

Bootstrap downloads Blood 0.0.25 and verifies its release checksum before
extracting it under `.tools/blood`.
For [a standalone application and the package API matrix](docs/SDK.md),
run `scripts/check-sdk.sh`. The [two-client walkthrough](docs/SDK.md#build-two-clients-from-one-archive)
uses separate installs for a headless platformer and a textured asset and mesh test.
To check the development checkout instead,
run `scripts/check.sh`. This verifies source hashes and the
adapter patch, checks the entire workspace and runs the default tests.
It also sends five frame numbers through a C caller and a Node WebAssembly
caller. Both hosts expect normalized phases of `[0, 0, 0.25, 1, 1]`.

## Build outside the checkout

[Build Glider, change a rule and compare captures](examples/glider) to
try native Linux and browser targets together. The project keeps the
application, selected SDK sources, rebuild script and tests in one new
directory. With the [Linux prerequisites](examples/glider#build-test-and-capture-in-one-command)
installed, run

```sh
examples/glider/run.sh ../my-glider
```

For an animated, lit model with editable jump timing and a stereo
landing sound, follow [Afterglow](scripts/conformance/studio). Its launcher
uses the same Linux host setup plus NumPy and installs the selected SDK
packages in a new project.

The [compatibility matrix](docs/VALIDATION.md#platform-compatibility)
distinguishes software rendering from hardware measurements.

[Choose a standalone client](scripts/conformance/SERVICES.md) to try cooked animation,
steering and physics, pointer input and drawing, or offline audio. Each
client installs only its selected packages from a local archive.

## Try two packages together

[Probe](examples/probe/README.md) installs only math and input in an
external workspace, then builds a Linux library and a browser app.
Rotate the box and inspect where the pointer ray enters and exits.

## Compare Linux and browser builds

[Mobile](scripts/conformance/README.md#indexed-draw-lists-and-recovery)
installs only math, scene transforms and graphics. It rebuilds a rotating
indexed mesh after WebGPU device loss and compares the result with native
offscreen readback.

[Glider](examples/glider/README.md) installs physics, animation and graphics
from a local source archive. Its conformance check compares simulation
draw records and GPU pixels, then lets you inspect the frames in a browser.

[Crossing](scripts/conformance/crowd) measures a 1440p WebGPU workload
with 50 animated characters driven by 50 physics bodies. It reports
simulation and render pass timings, allocation counts and uploads.
[Compare scalar, spatial, packet and gather reads](scripts/conformance/crowd#current-measurements)
with identical solver saves and pixel checks at a fixed quality.

## Play Relay

[Build a standalone, editable Relay project](scripts/conformance/relay)
to try the browser SDK outside this checkout.

[Relay](examples/relay/README.md) combines keyboard and touch controls, a planned route, physical contact and jumping, a skinned robot, WebGPU shadows and optional sound. The application owns the rules and clock.

## Play Topple

[Topple](examples/topple/README.md) is a one-button stacking game in the browser. It uses bbox3d physics, input, lit graphics and sound, and lists what a new SDK user found.

## Play Volley

[Volley](examples/volley/README.md) is 3D pong against five rivals, in the browser and in a native window. It uses physics, input, graphics commands with bloom, and sound, and lists what was hard for a new SDK user.

## Compose a small application

Use [the project CLI](tools/cli/README.md) to create a minimal, observable, graphics or physics workspace. For optional native libraries and browser testing see the [Debian setup](docs/VALIDATION.md#reproduce-the-manual-suite).

After the default check, run `.tools/blood/blood run courier.main`.
The [courier example](examples/courier/main.blood) owns a five-tick loop.
It polls timestamped input, advances along a planned route while a button is
held, samples a Bloodshot bone at application time and writes a triangle
per tick. Release pauses both position and pose. Assertions check the pause
and arrival. The example produces draw records without opening a window.

The [integration handoff](docs/HANDOFF.md) lists tested revisions and
commands. See the [validation matrix](docs/VALIDATION.md) for the manual
native and Chromium suite, including GPU, audio and physics requirements.

## Workspace conventions

- Add each independent library at `packages/<name>/package.blood`, each
  implementation at `backends/<name>/package.blood` and each application
  at `examples/<name>/package.blood`. Regenerate the registry with `python3 scripts/workspace.py > workspace.blood`.
- Declare only required dependencies and capabilities. Keep host handles,
  ABI declarations and cleanup in the adapter. Report unsupported features
  explicitly. Document units, coordinate conventions and ownership at boundaries.
- Check [Bloodshot](vendor/bloodshot/src) and Blood packages before writing
  new code. Record source paths, adaptations, license, tests and measurements
  in the ledger. Keep upstream files intact.
- The development package `bloodshot` exposes extracted scalar, geometry and rig helpers.
  Its namespace is internal to the adapter layer. The hello fixture exercises
  it directly while SDK public interfaces are under development.

## License

Bloodsport is under the [MIT license](LICENSE). Code from other projects keeps its
own license. The [reuse ledger](docs/REUSE.md) lists it.
