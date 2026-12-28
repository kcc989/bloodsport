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

## Approval and concurrent input

The additional render test compares immediate release with explicit approval
at the same four-pull budget. Each paired attempt includes an intentional
80 ms stall during transfer and a seek to tick 120. Linux suspends only
the test's disposable viewer and queues an XTest key on its private Xvfb.
Chromium stalls the test page after its first chunk and dispatches a slider
change. These injection points can charge the stall to different phase
counters. Use whole-attempt measurements to compare modes.

The test holds the old frame for pixel checks and seeks back to tick 60
before approval. It also lets one candidate expire, cancels another and
changes the manifest while a third is waiting. Both hosts retain the old
tick-60 pixels through all three failures. A successful replacement
reproduces the same new pixels in both approval modes on each host. A
restore separates the changed trials. The normalized revisions are
`1 1 1 1 1 1 2 3 4`.

Native logs first queue submission, return from the presentation call and
the wgpu work-done callback for the submitted frame. Browser records
`canvas.dataset.submitted` and `canvas.dataset.completed` using queue
submission and the resolution of `onSubmittedWorkDone()`. The callback
or promise is an observation of prior queue work completing, including any
delay in host scheduling. It does not measure GPU execution alone. Only
one completion observation can be outstanding. Another rapid replacement
can skip its diagnostic without blocking publication. Neither these
observations nor framebuffer pixel checks establish when a physical screen
displayed the result.

One installed-source-kit run on Xvfb/llvmpipe and Chromium 156/SwiftShader
gave these times in milliseconds from the poll request. Add the application's
edit-to-poll wait separately. Hold is included in the decision time. Dashes
mean the live revision stayed in use or that the browser has no corresponding
present call. Each row is one observation, including the test driver waiting
to verify pixels before approving. Shared-host contention varied between
attempts. The measured hold is intentional and adds latency.

| Trial | Hold | Decision | First submit | Present return | Queue completion observed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Linux unchanged, immediate | 0 | 405.8 | — | — | — |
| Linux unchanged, approved | 602.7 | 824.7 | — | — | — |
| Linux changed, immediate | 0 | 501.0 | 506.6 | 512.6 | 512.8 |
| Linux changed, approved | 596.4 | 778.8 | 794.3 | 794.4 | 794.5 |
| Chromium unchanged, immediate | 0 | 432.5 | — | — | — |
| Chromium unchanged, approved | 581.4 | 1049.7 | — | — | — |
| Chromium changed, immediate | 0 | 234.7 | 243.9 | — | 264.7 |
| Chromium changed, approved | 204.8 | 529.5 | 535.7 | — | 544.2 |

In both expiry checks the frame limit won. Linux counted 240 frames in
6.42 s and Chromium in 4.07 s. Neither uploaded the expired candidate.
The 10 s limit and its priority over a simultaneous approval are also
covered by the deterministic Blood test. Keep immediate mode when there
is no application reason to wait for approval.
