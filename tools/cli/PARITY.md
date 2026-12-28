# Compare application backends

Use `tools/cli/bloodsport describe` to discover the installed samplers and
renderers. Pass only executables you trust. The commands below assume a fresh
output location and run from the repository root.

## Interactive launch

Use the [scene prerequisites](../../examples/interactive-platform/README.md).
The native library needs no window. The browser run launches Chromium with
Playwright and a temporary loopback server.

```sh
examples/interactive-platform/build.sh
examples/interactive-platform/native.sh --library
cli=tools/cli/bloodsport
sampler=tools/cli/samplers/launch
"$sampler" --demo > target/launch-input.json
"$cli" sample --adapter "$sampler" --backend native --inputs target/launch-input.json --output target/native.json
"$cli" sample --adapter "$sampler" --backend browser --inputs target/native.json --output target/browser.json
"$cli" diff target/native.json target/browser.json
"$cli" summarize target/native.json target/browser.json
```

Each input is a pair of integer nanoseconds and ordered [kind, key] events.
The default 300 fixed steps exercise a launch, repeat and release at one
timestamp, focus loss and a second jump. Both backends use the Blood key
reducer, the same application and Rapier 0.22.0. The adapter records held
and pressed bits and decodes the complete 64-byte triangle record. This is
an observation of application output. It neither serializes the entire physics
world nor exercises SDL presentation. Native and Chromium 156.0.8078.79
WASM output matched exactly across all 300 ticks on Linux x86-64.

### Implement another sampler

The CLI invokes the specified program once in the current working directory.
Read one JSON object on stdin containing `format` (`bloodsport.samples.v1`),
`backend`, `inputs` (1–100,000 ordered JSON values) and `inputs_sha256`.
Echo format and digest in one JSON response on stdout with:

* `schema`, an application version string describing input and observation semantics.
* `snapshots`, exactly one JSON value per input, in order.
* `provenance`, an object with matching `backend`, runtime or device `adapter`,
  `driver` and `build` (a nonempty identifier or map of artifact SHA-256 values).
  State explicitly when a driver does not apply or its version is unavailable.

Use stderr for diagnostics and exit nonzero on failure. The CLI saves ordered
inputs, snapshots, SHA-256 digests of both, host, sampler executable hash and
full process duration. Digests use sorted keys and compact ASCII-escaped JSON
without nonfinite numbers. They detect accidental changes, not malicious edits.
A prior report can supply inputs. No path in a report selects a program.
Exchange only reports whose inputs and snapshots are appropriate to share.

`diff` requires matching schemas and checks inputs before each observation.
A mismatch exits nonzero and identifies the first tick, field, nested path
and differing values or missing side. Exact mode distinguishes booleans,
integers, floats and strings. `--atol 0.0001` allows an absolute error up to
that amount only between floating-point snapshot leaves. It never relaxes
input, type, integer, array ordering or object membership checks.

## Rendered rigs

Use the [rig prerequisites](../../examples/rig-view/README.md). Export
`WGPU_HOME` as an absolute prefix. Native capture uses wgpu-native 29.0.1.1.
The optional native SwiftShader selection below matches Chromium's driver
on the tested Linux installation. Omit those two environment assignments
to test the installed native default instead.

```sh
examples/rig-view/build.sh
examples/rig-view/native.sh
cli=tools/cli/bloodsport
crew=tools/cli/renderers/crew
VK_DRIVER_FILES=/usr/lib/chromium/vk_swiftshader_icd.json BS_ALLOW_NONCOMPLIANT=1 \
  "$cli" capture --renderer "$crew" --backend native --inputs tools/cli/renderers/poses.json --min-unique 6 --output target/crew-native
"$cli" capture --renderer "$crew" --backend browser --inputs target/crew-native/manifest.json --min-unique 6 --output target/crew-web
"$cli" compare target/crew-native target/crew-web --channel-tolerance 1
```

Each triple selects a count (1, 10 or 50), clip tick (0–119) and shadow
visibility. The browser adapter drives the real canvas, buttons and keyboard.
The native stream calls the shared rig ABI. Both compare RGBA rows 80–474
of the 960×540 image to exclude browser controls. The tolerance applies
per channel including alpha. Zero is the default. The result lists failing
frames, the first offending pixel in crop coordinates, changed pixel counts
and maximum absolute channel error. Compare only the images. The native
timing covers skinning through readback while the browser includes pointer
dispatch, animation scheduling and screenshot encoding.

All six poses were distinct. With SwiftShader on both paths the peak channel
difference was 1. Native SwiftShader returned no driver description, so its
manifest records unreported plus the device name. A separate Mesa 25.0.7
llvmpipe versus browser SwiftShader run **failed** this tolerance with peak
242. Different rasterizers can differ strongly at edges. Neither result is
a hardware GPU test.

## Aggregate measurements

```sh
tools/cli/bloodsport new ../timed --template observable
tools/cli/bloodsport bench --project ../timed --scenario deadlines --repeat 20 > target/a.json
tools/cli/bloodsport bench --project ../timed --scenario deadlines --repeat 20 > target/b.json
tools/cli/bloodsport summarize target/a.json target/b.json
```

The summary pools raw nanosecond samples by identical configuration and
output fingerprints, then recomputes median and nearest-rank p95. Different
hosts, builds, samplers, inputs or output digests stay separate. Sampling
includes program startup and transport. Launching Chromium can dominate
these measurements. A single sample is a smoke check, not a throughput test.

## Diagnose pixel differences

```sh
tools/cli/bloodsport compare target/crew-native target/crew-web \
  --channel-tolerance 1 --edge-tolerance 5 --output target/diagnostics
python3 tools/cli/test_visual.py
```

Exact RGBA equality is the default. Both thresholds are bounded at eight
channel levels. The **channel** tolerance applies to all included pixels, so
leave it at zero to catch small global color or opacity changes. The optional
**edge** tolerance must be higher. It applies only to RGB at pixels where
both images have at least 32 levels of local contrast in an RGB channel
within a 3×3 neighborhood. This is a heuristic for high-contrast features.
It cannot identify the cause of a difference.

The edge allowance is all-or-nothing per frame and capped at 0.5% of included
pixels, rounded down. If more pixels would need it, all fail. Any larger error,
non-edge error or alpha error beyond the global tolerance still fails.
The command exits nonzero on failing pixels. It retains per-frame raw change
counts and maximum errors even on success.

An optional `--mask FILE` takes a same-size, single grayscale PNG with only
0 and 255 values. White includes pixels. Black exclusions are counted
separately. All-black masks fail. The mask is common to both captures and
all frames. Edge classification uses the full original neighborhood.

Choose a new directory for `--output`. It receives `report.json` and one
diagnostic PNG per frame. The report identifies the exact manifest bytes,
input sequence, decoded frame and grayscale mask hashes (SHA-256), renderer
and available adapter provenance. It includes mean maximum-channel error
over included pixels, counts for both regions before edge allowance, first
failing pixel and a bounding box with exclusive right and bottom coordinates.
`max_channel_delta` includes masked pixels. `included_peak` excludes them.

| Color | Meaning |
| --- | --- |
| Black | Unchanged |
| Gray | Changed outside the mask |
| Blue | Within global tolerance |
| Teal | Within the bounded edge allowance |
| Orange | Failing edge |
| Red | Failing interior |

On the six-frame Mesa/SwiftShader pair above, the first frame had 343 edge
and 83 interior differences above one channel level. Even with edge tolerance
eight, 366 pixels failed. All six frames remained different. The matched
SwiftShader pair passed with channel tolerance one and no edge allowance.
