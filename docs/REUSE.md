# Reuse ledger

[The machine-readable index](reuse.json) maps SDK, example and tool
directories to their integration method, detailed source records,
benchmark command and limits. The top-level targets describe the SDK.
Consult each record for the targets actually exercised. After adding a
directory or updating a dependency, stage it in Git, update the index
and run `python3 scripts/check-reuse.py`. This checks directory coverage,
record paths, structured Blood and Bloodshot revisions, and dependency
lock hashes. It does not inspect legal terms or execute benchmarks.

[Bloodshot at 9cd73ba](https://github.com/anomalyco/bloodshot/tree/9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96)
is vendored under [vendor/bloodshot](../vendor/bloodshot). The complete
1,632-file `src` Git tree matches upstream. Also included are the
[MIT license](../vendor/bloodshot/LICENSE), [third-party notices](../vendor/bloodshot/THIRD-PARTY-NOTICES.md),
workspace manifest and upstream Blood package pin. Fonts, lunar data, other
assets, external packages and film tools are excluded. Retain the notices
for the included shader data. The full host is outside the build.

## Tested subset

Paths are relative to the upstream tree. The original package requests
UI, audio, filesystem, process and host FFI dependencies. The independent
`backends/bloodshot-core` package needs only the release standard library.

| Source | Decision | Evidence |
| --- | --- | --- |
| src/core/math/rational.blood | Extract unchanged with private implementation and embedded tests | Four native tests including reduction, overflow, parsing and rounding |
| src/core/math/scalar.blood | Extract with [one patch](../vendor/patches/scalar.patch) replacing the UI clamp with std.f32.clamp to avoid importing UI | Embedded scalar test, native hello, C and WASM buffer checks for finite inputs |

Blood 0.0.23 (upstream requirement) and 0.0.25 both passed the five native
upstream tests on x86-64 Linux with Debian Clang 19.1.7. We selected 0.0.25
for the host fixtures and its bundled standard store (vintage e480e909).
No external Blood packages enter this subset. Node 24.22.3 exercised the
WASM library. The bare WASM executable cannot use native standard output.
Browser, macOS and other architectures remain unverified.

Run `.tools/blood/blood bench -k phase --samples 10` for the optimized
frame loop. A Linux cloud run measured 1.34 ns median, 1.73 ns p95 per
iteration and 952 KiB peak RSS. This includes cycling frames and counting
threshold crossings. Compiler optimizations can simplify the computation.
This microbenchmark says nothing about whole-frame cost.

## Scope and licensing

Bloodsport currently has no project-wide license file. A public checkout
and the local evaluation kit do not supply a general redistribution grant.
The upstream licenses below apply to their respective sources. Preserve
copyright, license and applicable notice files when reusing those sources.
Resolve the license for new project code with its owners before publishing
a package. Recheck obligations for each linked binary, shader and web bundle.

[Locked dependency declarations](DEPENDENCIES.md) cover Cargo
including transitive packages. These are metadata checks, not a legal
clearance or a complete inventory of the host operating system. In particular
`unicode-ident` also declares Unicode-3.0. Compilers, browser, GPU driver,
Playwright and Pillow are external development tools. See the
[verified versions](VALIDATION.md). The kit excludes compiled code and Cargo
artifacts.

The separate [asset inspection example](../examples/assets/README.md)
fetches the Khronos BoxTextured (Cesium, CC BY 4.0, logo trademark terms)
and BoxVertexColors (Marco Hutter, CC0) samples by digest. The samples
stay outside the Git tree and source kit.

## Source and adapter inventory

| Consumer or area | Upstream use and license | Source record and evidence |
| --- | --- | --- |
| Animation, assets, skin and mesh | Bloodshot MIT excerpts for bones, puppet, camera, transforms, GLB, rigid math and Hermite basis. Local adapters expose caller-owned storage. | [Source hashes](../backends/bloodshot-core/sources.sha256), [line ranges](../backends/bloodshot-core/verify.py), [mesh](../examples/mesh/reuse.json), [skin profiles](../examples/skin/README.md) |
| Graphics and draw | Bloodshot MIT WGSL and Linux compute setup. Native bgpu 0.1.4 (MIT), a Blood port of wgpu, is external. Browser uses WebGPU. | [Shader paths and hashes](../examples/draw/reuse.json), [native library](../examples/draw/README.md#native-offscreen-check), [rig scenes](../examples/rig-view/reuse.json) |
| Audio | Bloodshot MIT mixer and Blood MIT core, ring and automation extracts. SDL2 2.32.4 (Zlib) via the system library or browser Web Audio. | [Extraction paths and timings](../packages/audio/reuse.json), [SDL](../backends/audio-sdl/reuse.json) |
| Platform, input and headless | Bloodshot viewer conventions informed the event boundary. No viewer runtime. Native SDL2 2.32.4 (Zlib), browser DOM or scripted host. | [Inspected paths, ABI and timing](../examples/platform-only/reuse.json) |
| Navigation | [bnav](https://github.com/Joseluk/bnav) (MIT), a Blood port of Recast, Detour and DetourCrowd (Zlib). Copied into the repository and changed here. | [Source and changes](../packages/bnav/reuse.json), [license](../packages/bnav/LICENSE), [notices](../packages/bnav/THIRD-PARTY-NOTICES.md), [measurements](../packages/nav/reuse.json) |
| bbox3d | [bbox3d](https://github.com/Joseluk/bbox3d) (MIT), a Blood rework of Box3D (MIT). Copied into the repository to be changed here. | [Source and changes](../packages/bbox3d/reuse.json), [license](../packages/bbox3d/LICENSE), [notices](../packages/bbox3d/THIRD-PARTY-NOTICES.md) |
| Physics | Reviewed Bloodshot rigid simulation. Rapier 3D 0.22.0 (Apache-2.0) supplies missing queries and body management through local bindings. | [Source review and timings](../backends/physics-rapier/reuse.json), [lock](../backends/physics-rapier/Cargo.lock) |
| Replay, CLI and inspector | Replay hash adapted from Bloodshot `src/host/capture/frame_hash.blood` (MIT). New local tracing, template and inspection code. | [License copy](../extras/replay/LICENSE.bloodshot), [source digest and CLI measurements](../tools/cli/README.md) |
| Applications and helpers | Local clock, world and action helpers are optional. Fixtures use generated geometry, procedural sound and captures of local tests. The optional [KayKit Adventurers Knight](../examples/rig-view/CHARACTER.md) is CC0-1.0, verified by hash and excluded from the kit. Relay combines the adapters above. | [Relay](../examples/relay/README.md), [interactive platform](../examples/interactive-platform/reuse.json), [application checks](VALIDATION.md) |

The default check verifies the vendored tree, rig excerpts, three
[Blood core files](../packages/audio/core.sha256) and the region mixer.
[Blood 427981f](https://github.com/anomalyco/blood/tree/427981f4d5a53da52eaa1f70b75170bd23c2de46/pkg/audio)
also supplies the adjusted ring namespace and automation functions.
See its [license](../vendor/blood/LICENSE) and [notices](../vendor/blood/THIRD-PARTY-NOTICES.md).
To verify the latter two against hashed upstream downloads, and to check
locked dependency declarations using Cargo, run from the root in Bash

```sh
set -eo pipefail
packages/audio/extract-ring.sh | cmp - packages/audio/ring.blood
packages/audio/extract-curve.sh | cmp - packages/audio/curve.blood
python3 scripts/licenses.py | cmp - docs/DEPENDENCIES.md
```

## Reproduction

[The lock](../vendor/bloodshot.lock) records the Git revision, source tree
and upstream package snapshot. From a clean checkout, `scripts/vendor.sh
--refresh` re-fetches that exact revision, overwrites the selected paths,
checks the SHA-256 inventory and reconstructs both extracted modules.
Run `scripts/vendor.sh` without arguments for offline verification only.
For upgrades review the new tree, notices, package pin and patch before
regenerating the sorted inventory from the vendored directory with
`find . -type f | LC_ALL=C sort | xargs sha256sum > ../bloodshot.sha256`
on Linux. Remove obsolete files when updating. Repeat tests and benchmark.
