# Run and replay your own Afterglow tape

To capture inputs from an application window, see [live recording](LIVE.md).

Follow the [studio setup](README.md#reproduce-a-motion-and-audio-regression)
through installation and the environment exports. Leave the working
directory at the checkout root. Use a trusted installed build and new
output directories. If you edit Blood source, run the studio's
`python3 "$lab/studio/rebuild.py"` first. This adapter uses the existing
native and WASM binaries.

```sh
tool=tools/cli/afterglow/tape.py
python3 "$tool" "$lab/studio" "$lab/first" --tape tools/cli/afterglow/hold.json
python3 "$tool" "$lab/studio" "$lab/verified" --replay "$lab/first"
```

The second command verifies the build and saved artifacts, starts a fresh
Linux process and Chromium instance and runs all 120 ticks. Require exit 0
and `verified_replay` equal to true. This includes exact per-host PNG hashes,
motion and PCM bytes, expanded inputs, observations, capture executable,
browser version and renderer labels. The result is specific to this build
and environment. Keep the original receipt and tape. Hashes detect accidental
changes and do not authenticate a build.

## Author a tape

```json
{
  "format": "afterglow.tape.1",
  "events": [{"tick": 35, "space": true}, {"tick": 39, "space": false}],
  "frames": [34, 51, 67, 96]
}
```

Use at most 8 KiB, 32 Space transitions and 1–8 capture ticks. Both lists
use strictly increasing integer ticks from 0 through 119. Space starts up.
Each transition sets the held value starting at that tick until the next
event or the end. An empty event list runs without a jump. The app owns
edge detection, grounded checks and the single landing sound. A sequence
that produces a second landing fails in `studio_motion`. The adapter never
silently drops an extra press.

The runner stages only the needed host and build files in a temporary
directory. It adapts the two pinned host input sites and native shot list
there. The installed project and its simulation loop stay unchanged.
Only the staged web assets are served on loopback. The result contains
the following evidence.

- `tape.json` and `inputs.json` hold the validated tape and the 120 sampled
  actions shared by both hosts.
- `motion.bin` contains 120 rows of 12 little-endian float32 values.
  `impact.f32` contains 4,800 interleaved stereo float32 frames at 48 kHz.
  Both buffers must agree byte for byte between Linux and Chromium. A
  landing of zero means no impact and silent PCM.
- `native-TICK.png` and `browser-TICK.png` come from the offscreen target
  and application canvas. Between hosts, RGB values may differ by one level.
  Each host must reproduce its own encoded images exactly on replay.
- `record.json` projects the public motion and impact fields under
  `afterglow.motion.1`. The `afterglow.replay.1` receipt pins the source
  hosts, binaries, tools and output hashes.

## Diagnose the recorded observations

```sh
tools/cli/bloodsport diagnose --recorded "$lab/first/record.json" \
  "$lab/verified/record.json" --inputs "$lab/first/inputs.json" \
  --select height --select impact_sha256 --output "$lab/review"
tools/cli/bloodsport inspect "$lab/review/candidate.json" --stream height --ticks 51:51
python3 tools/cli/afterglow/test_tape.py "$lab/studio"
```

Recorded comparison reads saved values only. Use the same expanded inputs
across builds and capture a new trial for each build. Use `--replay` to
verify a repeat on the original build. On the tested Linux and Chromium
156 SwiftShader setup, the held jump landed at tick 67 and the late jump
at 84. Both and the silent run replayed exactly. The tests also cover
stale receipts, damaged evidence, unsupported event sequences and bounds.
