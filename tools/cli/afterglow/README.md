# Diagnose Afterglow from recorded observations

[Record a live jump](LIVE.md) in SDL or Chromium with focused start and
stop controls, then replay the resulting tape.

Try [custom input tapes](TAPES.md) for held actions, selected frames and
exact fresh replay on the same build.

Run the [Afterglow studio](../../../scripts/conformance/studio/README.md)
outside the checkout. Its application supplies the input tape, simulation,
animation, light selection, impact sound and render passes. This optional
adapter reads the studio's checked outputs. The CLI only sees public data.

## Reproduce a motion and audio regression

Use the studio's Linux x86-64 prerequisites, including Python 3.11+,
Playwright, Pillow, NumPy, LLVM 19, Rust with the WASM target, Chromium
and Vulkan. The install fetches the checksum-pinned CC0 KayKit Knight
and builds the host source kit. The following commands use Chromium's
software Vulkan driver for native readback too. Adjust the ICD path for
your install. Run only trusted projects.

```sh
lab="$(mktemp -d)"
export VK_DRIVER_FILES=/usr/lib/chromium/vk_swiftshader_icd.json
scripts/conformance/studio/install.sh "$lab/studio"
export PATH="$PWD/.tools/blood:/usr/lib/llvm-19/bin:$PATH"
export WGPU_HOME="${WGPU_HOME:-$PWD/.tools/wgpu-v29.0.1.1}"
cli="$PWD/tools/cli/bloodsport"
python3 tools/cli/afterglow/exercise.py "$lab/studio" "$lab/experiment"
cd "$lab/experiment"
cat summary.json
"$cli" inspect failure-x/candidate.json --stream x --ticks 12:12
```

The script copies the application sources, web assets and installed SDK
to `working/`. It builds a control, reduces horizontal speed from 0.8 to
0.2 only during the takeoff step, then restores the original Blood source
and rebuilds. The installed app stays unchanged. Allow several minutes for
fresh Cargo builds. Inspect the corresponding `build.log` on failure.

- At tick 12 the character jumps and the horizontal position first changes.
- At tick 28 compare `control/native-1.png` with `failure/native-1.png`.
  Repeat with `browser-1.png`. The summary counts differing decoded RGB
  pixels for each host separately.
- At tick 44 the body lands. Its horizontal position determines stereo
  gains. Compare `control/impact.wav` with `failure/impact.wav`. The stream
  contains the SHA-256 of the entire raw stereo block at the landing event.
  Tick 44 is the event time, not a sample offset.
- The repair must recover the original motion and raw PCM bytes and both
  hosts' tick 28 frames. The studio also captures the landing at index 2.

Each `record.py` invocation runs the app's `rebuild.py` and `check.py`.
The checker compares Linux and Chromium's numeric values for all 120
motion rows and all 4,800 stereo float frames, verifies Web Audio buffer
submission and allows at most one channel level of RGB difference between
hosts. The record projects the checked native arrays. The checker runs in
a local browser with a temporary loopback server. It measures no physical
audio output. See `report.json` for the studio checks and `receipt.json`
for hashes of inputs to the build, binaries and recorded evidence.

## Compare another edit

From the checkout with the same environment, edit `working/app/motion.blood`
and capture another early jump. This runs the studio tests again. Preserve
the early-jump preset and expected landing times. The adapter pins the
native tape host to avoid accidentally labeling different inputs.

```sh
exp="$lab/experiment"
python3 tools/cli/afterglow/record.py "$exp/working" "$exp/edit"
"$cli" diagnose --recorded "$exp/control/record.json" "$exp/edit/record.json" \
  --inputs "$exp/control/inputs.json" --select x --select impact_sha256 \
  --output "$exp/review"
```

Open `review/timeline.html` locally. A difference exits 1 with a JSON
verdict. Inspect `first_divergence` and the two record digests in
`report.json`. Rebuild through the app to verify a repair. For other
applications use the [record format](../DIAGNOSE.md#compare-recorded-observations).

## Measured example

On Linux x86-64 with kit `ec12c0e1`, Chromium 156 and SwiftShader on
both hosts, recording took 109.89 s for the control with fresh build
outputs, then 14.14 s and 12.59 s with cached solver builds. These times
include compilation and studio checks. At takeoff, x moved from −0.630076
to −0.640076. The edit changed 27,118 pixels on each host at tick 28.
Repair changed zero against each host's own control. Native versus browser
RGB still differed by up to one level. This run used software rendering.
