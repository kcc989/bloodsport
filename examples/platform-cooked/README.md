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
