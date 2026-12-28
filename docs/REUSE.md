# Reuse ledger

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

## Integrated adapters

The [rig and mesh fixture](../examples/animation/README.md) checks extracted Bloodshot sources with `backends/bloodshot-core/verify.py`. The [audio ledger](../packages/audio/reuse.json) records the Bloodshot region mixer and the three MIT Blood audio files copied unchanged from [Blood 427981f](https://github.com/anomalyco/blood/tree/427981f4d5a53da52eaa1f70b75170bd23c2de46/pkg/audio/core) into `vendor/blood/pkg/audio/core`. Only the local package manifest is new. The root check verifies the file hashes, mixer extraction and emitted PCM. See [license](../vendor/blood/LICENSE) and [notices](../vendor/blood/THIRD-PARTY-NOTICES.md).

## Next candidates to evaluate

Inspect `src/geometry/mesh/mesh3d.blood`, `src/character/rig/bones.blood`
and `src/character/mesh/skin.blood` for an application-driven mesh and pose
fixture. Check `src/audio/mix.blood` for ownership and allocation behavior
before adapting it for real-time playback. None are linked by hello.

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
