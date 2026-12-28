# Inspect local cooked assets

This example streams the two files of a cooked skin through the same Blood
[asset catalog](../../packages/assets/CATALOG.md) on Linux and Chromium.
The application owns the choice of files, load order, budget and retry. It
prints vertex, joint and track counts only after both entries pass their
size, hash and typed format checks.

## Run

Use Blood 0.0.25 on PATH or set BLOOD to its executable. The native client
needs SDL2 development files for linking. Python 3 runs the local server
and offline fixture tools. From the repository root, create a disposable
test skin or supply a directory from the [offline cooker](../assets/COOKING.md).

```sh
demo=$(mktemp -d)
python3 examples/skin/fixture.py "$demo/input.glb"
python3 examples/assets/cook.py "$demo/input.glb" "$demo/cooked" --node 0 --clip 0
examples/platform-cooked/run.sh native "$demo/cooked"
examples/platform-cooked/run.sh restart "$demo/cooked"
examples/platform-cooked/run.sh web
```

The native restart command cancels after the first mesh chunk, closes the
request and reloads that slot under a fresh catalog generation. The browser command
serves only executable code and the page on http://127.0.0.1:8080/ (override
PORT if needed). Select manifest.json, mesh.bmas and clip.bmas together and
click Load. Use Cancel during a read or Restart after it finishes. Small
files may finish before a manual click. Selecting another set aborts the
previous read. The expected fixture output is
`10280 vertices · 17 joints · 18 tracks`.

Use a trusted cooked directory or trusted build manifest. The digest checks
consistency with that manifest. It does not authenticate the publisher.
The native adapter uses fixed relative keys below the selected directory
and refuses symlinked files. The browser receives explicit file or folder grants and
never fetches asset URLs, uploads the inputs or uses paths from metadata.

## Pin a build

The selected manifest already supplies the expected SHA-256 and byte length
of each payload. To establish which manifest you intended to load, obtain
the SHA-256 of its **exact bytes** from a trusted build. Save that digest
separately. A hash calculated from a replacement at load time cannot identify
the original. For a local demonstration after cooking, run

```sh
pin=$(sha256sum "$demo/cooked/manifest.json" | cut -d' ' -f1)
examples/platform-cooked/run.sh pinned "$demo/cooked" "$pin"
```

Paste the 64 lowercase hex digits in the browser's optional digest field
before Load. Use `run.sh window DIR SHA256` to pin every native window
reload. A mismatch stops the load before any mesh or clip read. Even a
whitespace change matters. Leave the field empty or use the original
`native` or `window DIR` mode to trust the selected manifest itself.
The pin covers manifest bytes and the payloads referenced by its hashes.
It does not identify a publisher or validate a separate source scene.

Capture `session.next(slot)` before dispatch. Pass the returned catalog
request back with the bytes. After the expected length, the next request
has a zero limit. Wait for transport EOF and pass that request to
`session.end`. Until both EOFs succeed the session refuses decoding.
Cancellation or transport failure discards the affected reservation even
when all expected bytes already passed the hash check. Retry only after
closing the old transport. `session.retry(slot)` increments the generation
inside the same catalog. Requests never cross session boundaries.

| Result | Meaning and recovery |
| --- | --- |
| 1 | Verified EOF. Both slots must succeed before decoding. |
| −1, −2 | Read or request failed, or the manifest or budget was rejected. Check the source and limits. |
| −3, −9 | Payload ended early or exceeded the declared length. Select a complete matching pair. |
| −8 | Cancelled. Native restart retries once. Browser Restart creates a fresh session. |
| −10 | Payload hash mismatch. Discard staged bytes and obtain the expected payload. |
| −11, −12 | Decode failure or preview limits exceeded. Check the cooked format and scene size. |
| −13 | POSIX payload changed during transfer. Retry from a stable source. |
| −14 | Manifest digest mismatch. Check the build and selection. Malformed pin syntax is rejected before loading by the UI or shell. |
| −15 | Stale terminal request. Ignore it without mutating the active load. A stale chunk returns false. |

## Resume an interrupted mesh

Use `examples/platform-cooked/run.sh resume "$demo/cooked" "$pin"` to
exercise a cancelled read followed by one retry. This CLI mode deliberately
stops after the first mesh chunk and reports how many bytes it reused. It
leaves files untouched. Ordinary restart still reads from zero.

In the browser, supply the manifest digest and check **Retain up to 64 KiB**
before Load. Cancel after progress starts, then click Restart. Reuse is
off by default. The page keeps at most the first incomplete mesh prefix in
memory for the same selected File and digest. A changed selection or pin,
disabling reuse or leaving the page clears it. Cancellation before any
mesh bytes or a mesh fitting entirely in the first chunk leaves no prefix.

The application supplies the prefix to a fresh catalog load, then starts a
new local read at that offset. The limit still applies to the whole file.
Neither host skips full payload SHA-256 or successful EOF. Only the assembled
bytes are checked. A valid cached prefix can replace bytes that have changed
on disk. If the goal is to audit the entire current file, disable reuse.
Progress counts bytes supplied to the catalog, including reused bytes.
A digest mismatch rejects the load and drops the prefix. The next attempt
starts at zero. An already published clip continues playing.

The test cancels with an intentionally corrupt first chunk, checks the
resumed digest failure, then verifies that Chromium reads from zero on
the next attempt. It also tracks actual File slice offsets and switches
selections with a pending cache. The cache writes nothing
on disk. It is outside the catalog's 16 MiB budget.

## How the adapters work

- [Shared Blood code](session/session.blood) reads a manifest of up to 4096
  bytes. It reserves at most 16 MiB of raw payload in the catalog, supplies
  sequential ranges of up to 64 KiB and waits for transport EOF before
  decoding. The budget excludes scratch buffers and decoded data. Each
  session owns a catalog. Every opened session releases both handles.
- [Native](native/main.blood) grants AssetFiles, reads the small manifest
  synchronously, then polls one [worker request](../platform-only/README.md#asynchronous-byte-transport)
  at a time. The CLI sleeps briefly on Pending. A frame-based caller can
  poll on its own schedule. Closing joins a worker and may wait on OS I/O.
- [Browser Blood](web/web.blood) imports one pull operation. The
  [browser adapter](web/inspect.js) uses WebAssembly JS Promise Integration
  to suspend Blood during FileReader reads and resume with a fresh memory
  view. No complete second copy of either payload is staged by the host.
  The browser needs WebAssembly.Suspending and WebAssembly.promising.
  Hashing and decoding run synchronously and cannot be interrupted.
- Both reuse the [Bloodshot core](../../backends/bloodshot-core/verify.py)
  via assets. Native uses the [pinned MIT path helpers](../platform-only/reuse.json).
  The example adds no vendored code or binary content.

## Verification

Run `examples/platform-cooked/run.sh check` with Playwright for Python and
Chromium (set CHROMIUM if outside /usr/bin/chromium). It builds a separate
workspace, checks and tests Blood, cooks the generated fixture offline and
runs both clients. The browser test cancels after 65,536 bytes, restarts and
checks the request log. Both clients reject a truncated, oversized and
same-length corrupted clip with the original timestamp. Each variant is
prepared separately and made read-only before selection. A valid manifest
with an added space passes unpinned loading and fails against the original
pin. Metadata alone cannot establish content identity.

Use `examples/platform-cooked/run.sh installed-check` to run the same tests
against a locally packed, installed and audited SDK. The script selects
assets, animation, indexed graphics, platform_native and platform_web
with their dependencies. Both platform adapters come from the installed kit.
Supply SDL2 headers and libraries separately on the build host. The offline
fixture generator also runs from the checkout.

The Linux x86-64 run with Chromium 156 used 574,784 mesh bytes and 497,468
clip bytes. Browser and native results matched. This is a correctness check.
Other browsers and macOS were not exercised. The [Windows reader](../platform-only/WINDOWS-FILES.md) was cross-linked
separately. This example has no verified Windows build.

## Play a verified clip

Use the same three files and the same web command above. With WebGPU,
the page uploads a shaded, indexed mesh after the catalog verifies both
entries. Click Restart, then Cancel to leave the old mesh drawing. Click
Replay clip to return to the start. Pause and Resume control the timeline.
Drag the frame slider to seek and pause.

For a native SDL window on Linux, install SDL2 development files, Clang 19
with C23 embed support and the [bgpu 0.1.4 library](../draw/README.md#native-offscreen-check).
Point WGPU_HOME at the directory containing include and lib.

```sh
scripts/bgpu.sh
export WGPU_HOME="$PWD/.tools/bgpu-v0.1.4"
examples/platform-cooked/run.sh window "$demo/cooked"
```

Press **R** to reload, **C** to cancel a pending read, **Space** to replay
the clip and **Escape** to quit. Press **P** to pause or resume. Keys
**1** through **4** seek to each quarter of the clip and pause. The window title shows the transport
state. A cancelled or rejected replacement keeps the last verified mesh.
The console reports how many frames were presented during each attempt.

### Replace the mesh and clip together

For a trusted development directory, run the unpinned window and press
**R** once per poll. In a supporting browser click **Choose reload folder**,
select that directory and click **Poll folder** after editing. The browser
reopens just the three named files. A read requires an existing grant.
If access expires, the app leaves the old preview running and asks you to
choose again. There is no timer or automatic permission request. Folder
polls disable prefix reuse. With only file input support, select three
new snapshots to pick up edits. Restarting a snapshot cannot follow a path.

The [batch check](web/batch.blood) uses one caller-owned
[reload state](../../packages/platform/reload.blood) per preview. A ticket
covers the exact manifest, both catalog entries and the prepared clip.
After validating both hashes and EOFs and preparing the animation, the
host reads the manifest again. Changed bytes, superseded tickets, failed
reads and cancelled batches leave the previous generation intact.
The render owner stages a new GPU mesh before committing the revision and
swaps the pair without yielding to another frame. Revalidating an identical
manifest reports Unchanged and preserves playback. A published new revision
starts at tick zero. Metadata-only inspection has no live preview generation.

This is a single publication point in the application. The filesystem
does not provide a multi-file transaction. Publish payloads first and the
manifest last. A poll can miss intermediate edits, a change followed by
a revert or a write after the last check. A validated set can therefore
lag the newest files. Pins still apply on every poll. Change a pin only
from a trusted source. GPU device loss can still stop presentation.

### Choose a staging budget

Use **R** for the original one-pull cadence. For an individual Linux poll
press **V** to allow up to four 64 KiB pulls between presentation yields.
The WebGPU viewer offers the same opt-in checkbox. The choice is captured
at the start of each attempt. File workers, JSPI suspension and timing stay
under application control. No automatic polls are added.

With four pulls enabled, an exact match to the live manifest allows a
[validation-only pass](web/web.blood). Both files must still pass their
full hashes, lengths and EOF checks. The [retain operation](web/batch.blood)
consumes the ticket and verifies that the manifest still matches. It
cannot advance the generation. This reuses just the displayed rig and
mesh. There is no history of previous builds. A changed manifest takes
the full decode and upload path. See [timings and limits](TIMING.md).

### Choose when a replacement can appear

Normal polls publish as soon as the checks pass. For a review step on
Linux, press **G** to poll with four pulls per yield and hold the candidate.
When the title says Staged, press **Enter** to apply or **C** to discard.
In the WebGPU preview select **Hold the next verified replacement for
approval** before starting a read. Use **Apply after frame** or **Cancel**.
The browser checkbox stays selected across polls until cleared. The first
clip loads directly because there is nothing to replace.

The app keeps one live clip and at most one prepared candidate. It can still
play or seek the old clip. While waiting, no replacement GPU mesh is
allocated. The [shared Blood function](web/batch.blood) requires a new
frame of the old clip after approval and expires the pending decision at
240 submitted frames or ten seconds, whichever arrives first. The hosts
observe these deadlines when scheduled. A stalled driver or frozen tab can
delay cleanup. The browser also cancels a held request on visibility loss
or preview teardown. A new selection supersedes the pending load.

On release the host checks the manifest again, then completes the normal
ticket and resource checks. A rejection, cancellation or expiry keeps the
current revision. The deferred path adds intentional waiting time and
does not guarantee a particular scanout frame. Unchanged files still use
the selected validation policy. Holding an exact live match needs only the
validation state. See [stall and completion results](TIMING.md#approval-and-concurrent-input).

### Application loop and ownership

The [Blood frame function](web/preview.blood) and the [catalog receiver](web/web.blood)
compile into both the native static library and the WASM module. The window
supplies the pull import in C. The page supplies it through JS Promise
Integration. Neither renderer opens an asset by path.

1. The application chooses the epoch and passes elapsed nanoseconds and the
   current viewport to the frame function. A 60 Hz platform pacer maps
   time to a tick modulo the clip length. The camera stays fixed. Playback
   advances only while active. Resume discards time spent paused or hidden.
   Replaying an elapsed timestamp selects the same pose after skipped frames. This
   clock describes presentation, separate from the [input recording format](../platform-only/README.md).
2. The [SDL loop](native/window.c) polls events, handles resize and presents
   through a window surface while the worker reads. The synchronous Blood
   pull calls back into this pump, yielding after each pull by default.
   The [browser loop](web/preview.js) uses requestAnimationFrame and a
   separate WASM instance for rendering. The loader yields between groups of pulls.
   Background tabs may throttle the animation callbacks and delay loading.
3. After validation, `animation.sample_skin` evaluates every tick of the
   clip at 60 Hz. The host retains bind vertices and packed joint matrices.
   Each new tick runs `animation.skin_positions` in 128-vertex blocks and
   updates the existing XYZ buffer. The vertex and index limits are 65,536
   and 196,608. The clip must fit 256 nodes, 128 joints, 30 seconds and
   32,768 total joint matrices. Length rounds up to a whole tick. A rest
   pose lasts one tick. Each full load reserves about 7.5 MiB of host output
   storage in addition to catalog, decoded rig and device memory. During
   replacement, the previous clip retains its own storage. Hashing, decoding,
   palette sampling and upload are synchronous. Cancel applies to reads.
4. Each host creates the next mesh before releasing the previous one.
   Both reuse the SDK [WebGPU draw list](../../backends/gfx-web/list.js),
   [native draw list](../../backends/gfx-wgpu/list.h) and shared
   [shader](../../backends/gfx-web/list.wgsl). The application owns
   submission and shutdown. No GPU code or fixtures are vendored here.

### Portability and verification

| Environment | Behavior |
| --- | --- |
| Linux x86-64, SDL2, wgpu-native | Window and CLI tested on Xvfb with Vulkan llvmpipe |
| Chromium 156 with JSPI and WebGPU | File inputs, origin-private directory reload, cancel and WebGPU output with SwiftShader |
| JSPI available, WebGPU unavailable | Metadata inspection remains available |
| No WebAssembly.Suspending or promising | File selection disabled with an explicit compatibility message |
| Device or surface loss | Browser stops preview and requests reload. Native exits on unrecoverable surface errors |
| Windows and macOS | Window build script targets Linux. Windows reads cross-linked only. No Mac runtime test |

Run `examples/platform-cooked/run.sh render-check` with the dependencies
above plus Xvfb, xauth, xwininfo, XTest, Pillow and a Vulkan driver. The
isolated test drives SDL input and resize on its own virtual display and
checks changed pixels before and after cancellation. Chromium uses software
WebGPU test flags, checks canvas motion and cancels a reload after multiple
frames. The ordinary `check` command disables browser GPU access to exercise
the metadata path. Both commands test missing JSPI. Software checks make
no hardware performance claim.

The four-second test clip has 240 poses. The test seeks to ticks 0, 60,
120, 180 and 60 again. It checks that both hosts report the same Y coordinate
of vertex 2,560 to within 0.00001 and that each host reproduces its own
pixels at the repeated tick. The [Chromium capture](evidence/chromium.png)
and this native capture show the first quarter of the clip.

![Shell at tick 60 in the SDL window](evidence/native-quarter.png)

The render check uses an audited SDK install for both hosts, including the
native graphics headers and SDL adapter. It cooks a [second local fixture](variant.py)
with half the radius and reversed joint rotations. At tick 60 the tests
compare pixels through an unchanged poll, a mid-read manifest replacement,
a mixed mesh and clip, cancellation and a complete replacement. Both hosts
remained at revision 1 until the complete replacement at revision 2.
Restoring the original files advanced to revision 3 and reproduced the
original pixels.
The browser test uses real origin-private files with a simulated directory
picker and a simulated permission lapse. It does not verify system dialogs.

![Replacement at tick 60 in the SDL window](evidence/native-reloaded.png)

### Adapter discovery and lifetime

The native window borrows the graphics instance and selected adapter to
call [the optional bgpu helpers](../../backends/platform-native/adapter.h).
`bs_adapter_count` accepts a backend mask. The sample reports the total
and the Vulkan subset. A physical device can be exposed through several
backends. Counts are a point-in-time query and include candidates that
might not present to the current surface. The native enumeration
function has no capacity parameter for a returned handle array. This
adapter uses its count query only. It does not publish a handle array
or promise stable identifiers. `bs_adapter_info` reports the selected
backend, adapter class and timestamp support, releasing temporary member
storage. The graphics owner still releases the device, adapter and instance.

Browser `adapterInfo(adapter)` accepts the application's selected adapter
and returns an immutable snapshot. Count is null because WebGPU does not
offer enumeration. Fallback status may also be unknown. A timestamp feature
on the adapter does not establish that the device enabled it. The example
does not request timing queries. Device loss closes the preview. Reload the
page to request a new device. At shutdown the application cancels pending
reads, closes the current clip and draw context, unconfigures the canvas
and destroys its device.
