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
request and releases the catalog before starting again. The browser command
serves only executable code and the page on http://127.0.0.1:8080/ (override
PORT if needed). Select manifest.json, mesh.bmas and clip.bmas together and
click Load. Use Cancel during a read or Restart after it finishes. Small
files may finish before a manual click. Selecting another set aborts the
previous read. The expected fixture output is
`10280 vertices · 17 joints · 18 tracks`.

Use a trusted cooked directory or trusted build manifest. The digest checks
consistency with that manifest. It does not authenticate the publisher.
The native adapter uses fixed relative keys below the selected directory
and refuses symlinked files. The browser receives explicit File grants and
never fetches asset URLs, uploads the inputs or uses paths from metadata.

## How the adapters work

- [Shared Blood code](session/session.blood) reads a manifest of up to 4096
  bytes. It reserves at most 16 MiB of raw payload in the catalog, supplies
  sequential ranges of up to 64 KiB and waits for transport EOF before
  decoding. The budget excludes scratch buffers and decoded data. Each
  attempt uses a fresh catalog. Every opened session releases both handles.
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
same-length corrupted clip. The mutations use a disposable copy.

The Linux x86-64 run with Chromium 156 used 574,784 mesh bytes and 497,468
clip bytes. Browser and native results matched. This is a correctness check.
Other browsers and macOS were not exercised. Windows file access is unsupported.

## Render a verified pose

Use the same three files and the same web command above. With WebGPU,
the page uploads a shaded, indexed mesh after the catalog verifies both
entries. Click Restart, then Cancel to leave the old mesh drawing. Click
Replay orbit to return to the start of the camera motion.

For a native SDL window on Linux, install SDL2 development files, Clang 19
with C23 embed support and the extracted [wgpu-native v29.0.1.1 release](../draw/README.md).
Point WGPU_HOME at the directory containing include and lib.

```sh
export WGPU_HOME=/path/to/wgpu-native
examples/platform-cooked/run.sh window "$demo/cooked"
```

Press **R** to reload, **C** to cancel a pending read, **Space** to replay
the orbit and **Escape** to quit. The window title shows the transport
state. A cancelled or rejected replacement keeps the last verified mesh.
The console reports how many frames were presented during each attempt.

### Application loop and ownership

The [Blood frame function](web/preview.blood) and the [catalog receiver](web/web.blood)
compile into both the native static library and the WASM module. The window
supplies the pull import in C. The page supplies it through JS Promise
Integration. Neither renderer opens an asset by path.

1. The application chooses the epoch and passes elapsed nanoseconds and the
   current viewport to the frame function. A 60 Hz platform pacer maps
   time to 360 orbit ticks. Replaying the same elapsed timestamp produces
   the same transform after skipped frames. Replay resets the epoch. This
   clock describes presentation, separate from the [input recording format](../platform-only/README.md).
2. The [SDL loop](native/window.c) polls events, handles resize and presents
   through a window surface while the worker reads. The synchronous Blood
   pull calls back into this pump, consuming at most one chunk per iteration.
   The [browser loop](web/preview.js) uses requestAnimationFrame and a
   separate WASM instance for rendering. The loader yields between chunks.
   Background tabs may throttle the animation callbacks and delay loading.
3. After validation, the animation package samples one pose at one second.
   The preview rotates that fixed pose. It accepts at most 65,536 vertices,
   196,608 indices, 256 nodes and 128 joints. The framing fits the generated
   shell. Hashing, sampling, decoding and upload are synchronous and may
   briefly stall presentation. Cancel applies to the read stage.
4. Each host creates the next mesh before releasing the previous one.
   Both reuse the SDK [WebGPU draw list](../../backends/gfx-web/list.js),
   [native draw list](../../backends/gfx-wgpu/list.h) and shared
   [shader](../../backends/gfx-web/list.wgsl). The application owns
   submission and shutdown. No GPU code or fixtures are vendored here.

### Portability and verification

| Environment | Behavior |
| --- | --- |
| Linux x86-64, SDL2, wgpu-native | Window and CLI tested on Xvfb with Vulkan llvmpipe |
| Chromium 156 with JSPI and WebGPU | File picker, reload, cancel and WebGPU output tested with SwiftShader |
| JSPI available, WebGPU unavailable | Metadata inspection remains available |
| No WebAssembly.Suspending or promising | File selection disabled with an explicit compatibility message |
| Device or surface loss | Browser stops preview and requests reload. Native exits on unrecoverable surface errors |
| Windows and macOS | Window build script targets Linux. Windows transport is unsupported. No Mac runtime test |

Run `examples/platform-cooked/run.sh render-check` with the dependencies
above plus Xvfb, xauth, xwininfo, XTest, Pillow and a Vulkan driver. The
isolated test drives SDL input and resize on its own virtual display and
checks changed pixels before and after cancellation. Chromium uses software
WebGPU test flags, checks canvas motion and cancels a reload after multiple
frames. The ordinary `check` command disables browser GPU access to exercise
the metadata path. Both commands test missing JSPI. Software checks make
no hardware performance claim.

The [Chromium capture](evidence/chromium.png) shows the complete page. This
640 × 300 native window capture shows the previous 61,440-index mesh after
a cancelled reload. SDL presented five frames during that attempt and 19
during the next successful reload. The counts vary with host scheduling.

![Native shell after cancelling a replacement](evidence/after-cancel.png)
