# Integration contract

The application owns storage, update order, clocks and rules. No package
starts a loop on import. A headless consumer can select only its capabilities.

## Registry

`workspace.blood` lists development members. Add a first-level directory
with a unique package name and an explicit `package.blood`, then run
`python3 scripts/workspace.py > workspace.blood` from the repository root.
Regenerate after merging concurrent additions. Include each new directory
in [the reuse index](reuse.json) and run `python3 scripts/check-reuse.py`. Declare dependencies and
minimum grants in each manifest. Add an independent consumer check and
include portable tests in `scripts/check.sh`. Register new kit packages and
their host source files in `scripts/sdk.py`. Run `scripts/check-sdk.sh`
after committing. The combined archive is compared against the tracked
capability manifests, including nested packages outside the root workspace.

| Path | Role |
| --- | --- |
| packages/{animation,assets,audio,gfx,input,math,nav,physics,platform,scene} | Public interfaces and typed services |
| packages/bbox3d | Physics engine in Blood, without FFI. It will replace Rapier |
| packages/bnav | Navigation engine in Blood, without FFI. `packages/nav` uses it |
| packages/physics/{character,rig,sensing} | Nested optional adapters registered in selected projects |
| backends/{audio-sdl,bloodshot-core,headless,nav-web,platform-native,platform-web} | Blood implementations and host glue |
| backends/physics-rapier | Locked Rust implementation built separately |
| extras/{action,clock,replay,world} | Opt-in helpers |
| tools/{cli,cli/dispatch,inspector} | Headless runner and trace inspection |
| examples/{animation,audio,audio-sdl,courier,custom-world,draw,glider,hello,mesh,nav,physics,platform-only,platform-only/replay,platformer,probe,rig-view,skin} | Application-owned entry points |
| vendor/blood/pkg/audio | Pinned upstream dependency of the audio adapter |

## Resolve dependencies

With the pinned compiler on PATH, run `python3 scripts/package_graph.py`
for the registered Blood workspace or append one or more package names
for their transitive dependencies. For example, `python3 scripts/package_graph.py courier`
lists the application and seven dependencies. Output includes the version,
path, dependencies, capabilities and FFI flag that Blood reports. This
uses the CLI's package discovery and excludes alternate host manifests,
system libraries and generated browser glue.

The check rejects a dependency from a core package, adapter or vendored
library to an example, optional extra or tool, including through another
package. The [local installer](SDK.md) narrows this further to nine portable
public roots. The consumer grants the capabilities it uses and remains
responsible for the host, world and loop.

The [graphics conformance harness](../scripts/conformance/README.md) compares
three independent applications against installed packages on Linux and
Chromium. It checks the requested roots and transitive metadata on both
targets, including the physics FFI boundary. It compares indexed draws after
device recreation. Run it separately from CI.

## Host boundaries

These rules apply to new public host ABIs. Existing experimental entry
points need individual review before stabilization.

1. Scope symbols to an adapter. Export a no-argument unsigned 32-bit
   version probe. Major occupies the upper 16 bits, minor the lower 16.
   Reject missing probes, different majors or insufficient minors before
   accessing memory. Additive changes raise minor. Layout, ownership and
   semantic breaks raise major. Negotiate optional features separately.
2. Document scalar widths, units, alignment and endianness. Use fixed-width
   fields for shared records. Native slice lengths use C `size_t` and wasm32
   uses unsigned 32-bit element counts. Validate length against capacity,
   check multiplication and ranges before access. A null pointer requires
   zero length. Raw native pointers must point to valid caller-owned storage.
3. Borrow buffers for one synchronous call. Mutable ranges must be exclusive.
   Recreate JS views after calls that may grow memory. Release allocations
   through the allocator that created them. Persistent objects need explicit
   destruction and stale-handle rejection. Keep exceptions behind the ABI.
4. Distinguish unsupported operations, invalid input, insufficient capacity
   and backend failure. Define whether an error can write output. Exercise
   empty, normal and boundary inputs in actual host callers.

The [hello fixture](../examples/hello) demonstrates version 1.0 negotiation
and synchronous in-place transformation of one finite float32 slice.
The host owns the count and capacity. It is a trusted-buffer example with
no external record parser. The C and WASM callers cover empty and populated
buffers. Do not pass untrusted native addresses.

## Verification

Run `scripts/bootstrap.sh` then `scripts/check.sh` on Linux x86-64.
The root check typechecks all members, tests the default set, runs the
rig, navigation, audio, C and WASM fixtures and tests isolated CLI consumers.
For independent checks after bootstrap, put the pinned binary on PATH.

```sh
export PATH="$PWD/.tools/blood:$PATH"
examples/platform-only/proof.sh test
examples/animation/run.sh
examples/nav/run.sh
BLOOD_SOURCE="$PWD/vendor/blood" examples/audio/run.sh
examples/audio-sdl/run.sh
examples/physics/verify.sh
```

SDL audio requires SDL2 development files and uses the dummy and disk drivers.
Physics requires Rust and Cargo and builds Rapier separately. The native
platform example additionally needs SDL2 and a display for its native mode.
Node WASM checks do not verify browser behavior.

## Nested package boundaries

The nearest enclosing `package.blood` owns a source file, including
files in subdirectories without their own manifests. Selecting a parent
directory never grants all its optional child packages. For example,
`--package physics` excludes the [character helper](../packages/physics/character).
To exercise the helper in isolation, use Linux with Blood on PATH and
Cargo installed. Run this from the checkout root. It uses a new directory
and builds only the native solver. Audit the sources before adding the
compiled static library.

```sh
work=$(mktemp -d)
(
set -eu
sdk=$PWD/scripts/sdk.py
python3 "$sdk" "$work/hosts.tar.gz" --with-hosts
cd "$work"
python3 "$sdk" hosts.tar.gz --install sdk --package character >members.json
python3 "$sdk" hosts.tar.gz --audit sdk --package character >audit.json
python3 - <<'PY'
import json
from pathlib import Path
members = json.loads(Path('members.json').read_text())
lock = json.loads(Path('audit.json').read_text())
assert set(lock['packages']) == {'character','physics'}
assert set(lock['hosts']) == {'physics'}
Path('workspace.blood').write_text('Workspace { toolchain: "0.0.25", members: ' + json.dumps(members) + ' }\n')
PY
blood check
cargo build --locked --release --manifest-path sdk/backends/physics-rapier/Cargo.toml --target-dir "${CARGO_TARGET_DIR:-cargo}"
mkdir -p sdk/packages/physics/native
cp "${CARGO_TARGET_DIR:-cargo}/release/libbloodsport_rapier.a" sdk/packages/physics/native/
blood test sdk/packages/physics/character
)
```

The installer returns the paths to `physics` and `character`, plus Rapier
sources in the installation. It does not register either in your project.
Include both returned members in your workspace and grant FFI on the
dependencies as in the [motion consumer](../examples/physics/character/package.blood).
The character package is optional and stays out of the default checkout
registry. The host archive includes the helper source. The installer
selects it only by an explicit request or dependency.

Select `physical_pose` for [body and skeleton conversion](../packages/physics/rig).
It adds animation and the Bloodshot bridge to physics. Selecting both
`physical_pose` and `character` shares one Rapier host. The
[external motion check](../scripts/conformance/pose.sh) builds this
combination without a renderer, then compares native and Chromium results.

The [sensing integration](../packages/physics/sensing) also stays outside
the development registry. The combined host and extras kit checks its
explicit `bs_action` dependency separately. The graph check still rejects a
core package that reaches this extra through sensing. The [selection tests](../scripts/test-sdk.py)
verify both directions.
