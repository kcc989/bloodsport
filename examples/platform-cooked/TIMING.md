# Measuring local reload

Run `examples/platform-cooked/run.sh render-check` from the repository
root with the [render prerequisites](README.md#portability-and-verification).
The test builds both clients using the audited local SDK. The test
fixture contains 574,784 mesh bytes, 497,468 clip bytes and 240 poses.
Each complete pass takes 17 data pulls and two EOF pulls.

The app displays the current revision until a complete replacement is
accepted. A poll consumes one or four pulls per yield, including EOF.
Both use the existing one-chunk transport. The native worker can still
be pending. During a burst the application gives it one 1 ms retry before
pumping events again. Four pulls bound the work between yields to 256 KiB
of payload, with no extra queued file copies. This is a byte budget, not
a deadline. Filesystem waits, decoding and graphics submission can stall.

## Reading the measurements

Native prints a Timing line per poll. Chromium exposes JSON through
`document.querySelector("#timing").dataset.stats` and first submission
through `document.querySelector("canvas").dataset.submitted`. The test
prints the measured results. Times are in milliseconds except native
start, which is a CLOCK_MONOTONIC timestamp in nanoseconds.

- **Yield** measures time in the native frame pump during pulls or waiting
  for requestAnimationFrame. That time includes useful rendering.
- **Read** measures the remaining pull callback time, including transport,
  worker waits, copying and browser promises. Worker I/O can overlap yields.
- **Verify** measures time in the catalog call outside pull callbacks
  through the clip EOF callback. This includes parsing, staging and hashes.
- **Finish** runs from the clip EOF callback through return. It includes
  the final status check, typed decode, pose preparation and cleanup. A
  retained clip skips decode. A rejected mesh never reaches the clip EOF.
- **Upload** measures CPU time for sampling tick zero and staging GPU buffers.
  GPU completion is asynchronous.
- **Total** runs from the start of the poll through the publish decision.
  It also includes setup, manifest reads, final checks and other host work.
  First presentation or submission is measured separately for changes.

EOF is a practical timing boundary. These intervals do not isolate pure
disk, hash or shader performance. A cancelled callback may exit before
its timing is recorded. Compare completed attempts only.

## Example run

Linux x86-64 under Xvfb with llvmpipe and Chromium 156 with SwiftShader,
Blood 0.0.25. Both used the same locally cooked assets. Numbers below
are elapsed milliseconds. Each unchanged row gives independent column
medians from three alternating polls of the same paused clip. The first
pass of each changed asset had no cached decode for that revision.
These are single-run observations on a shared host with a warm filesystem.

| Host and operation | Pull budget | Yield | Read | Verify | Finish | Upload | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Linux full unchanged | 1 | 300.95 | 1.68 | 1.71 | 6.83 | 0.44 | 328.19 |
| Linux retain live | 4 | 86.21 | 11.64 | 2.87 | 0.02 | 0 | 116.73 |
| Linux new variant | 4 | 53.57 | 13.09 | 4.68 | 4.88 | 0.93 | 87.10 |
| Chromium full unchanged | 1 | 273.5 | 82.6 | 11.5 | 15.4 | 2.9 | 418.9 |
| Chromium retain live | 4 | 59.9 | 63.2 | 8.4 | 0.1 | 0 | 177.0 |
| Chromium new variant | 4 | 38.5 | 38.6 | 6.4 | 10.9 | 3.4 | 115.3 |

Render yields dominated the original cadence. With four pulls the browser
spent roughly as long reading as yielding. The native worker sometimes
needed a short wait for the next chunk. Reusing the live revision removed
the extra decode and upload, with no saved file reads. The comparison
changes both the cadence and reuse policy together. It cannot attribute
the whole difference to caching. Contention and frame pacing vary, and
a larger budget can delay input processing. No absolute timing threshold
is asserted.

The first Linux load without a live clip took 133.6 ms through the decision
and 178.6 ms through first presentation. The browser's initial load tests
a cancelled prefix retry, so the new variant is the browser's uncached
comparison. On a warm attempt a differing mesh with the old manifest
failed at pull 10 (213.5 ms native, 201.2 ms browser). A manifest replaced
during transfer failed after all 19 pulls (111.2 and 171.1 ms). Neither
uploaded a candidate or advanced the live revision.

### From a completed edit to the next frame

The fixture marks completion of the last file write or rename. The driver
then deliberately waits at least 50 ms before requesting a poll. Observed
wait includes input dispatch and automation overhead. The two changes
below go in opposite directions and are individual samples.

| Host and change | Edit to poll | Poll to first frame | Combined |
| --- | ---: | ---: | ---: |
| Linux variant, four pulls | 76.9 | 105.2 | 182.1 |
| Linux restore, one pull | 94.0 | 361.8 | 455.8 |
| Chromium variant, four pulls | 121.1 | 122.7 | 243.8 |
| Chromium restore, one pull | 110.2 | 340.4 | 450.6 |

The endpoint is return from surface present on Linux or first queue submit
in Chromium. Separate pixel checks verify the changed image and exact
restoration at tick 60. No scanout timing or physical display latency was
measured. Manual polling can wait indefinitely. An application polling
every T milliseconds ordinarily adds up to T before work begins, plus
any stalls. Transient revisions can be missed. Emit both payloads before
the manifest and keep the previously accepted pair until validation ends.
