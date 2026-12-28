# Export a recording without a general filesystem grant

Use the [standalone Blood entry point](save/main.blood) from this directory.
The following example requires Linux, a writable local filesystem supporting
anonymous temporary files and a completed recording from the runner.

```sh
./run.sh save "$PWD/relative.bsir" < session.bsir
./run.sh replay keys.bsip relative.bsir
```

Choose a fresh absolute destination. The first command validates the whole
BSIR stream before opening the output. It writes elapsed nanoseconds from
the first event, preserving event order, ties, source IDs, device IDs and
payloads. It never modifies the original recording. A second invocation
with the same path must report Exists. The example accepts at most 512
events (16,400 bytes). The generic byte export API caps each call at 16 MiB.

In `./run.sh web`, use **Download recording** or **Save recording as…**.
Use **Inspect recording** to replay a file selected with the browser's
file input. **Download bindings** saves the current BSIP profile separately.
Web exports rebase a snapshot so the live clock keeps advancing. Only
the recording's timestamps change. Review the data before sharing it,
since the raw recording still contains input and device information.

## Choosing a route

| Route | Caller selects | Confirmation |
| --- | --- | --- |
| Linux create-new | Absolute UTF-8 path in an existing directory | Saved after exclusive publication |
| Browser Save As | File chooser opened in a trusted user gesture | Saved after the writable stream closes |
| Browser download | Suggested leaf name and a trusted gesture | DownloadRequested, no confirmation of disk writes |
| Headless | Caller-provided buffer, permissions and occupancy | Saved after a complete copy |

Capability checks indicate available routes. They grant no access and do
not promise permission or filesystem support. There is no implicit
fallback from cancellation or denial to a download. The SDK has no
default directory, background persistence, file catalog or auto-save.

### Linux

Grant `platform_native.SavePicker` only to the path-selection boundary.
`export_routes().create_new` describes the compiled adapter.
`select_new(path)` accepts an absolute UTF-8 byte slice, at most 4096
bytes, with components up to 255 bytes. Empty components, NULs, dot
segments, colons, backslashes and symlinked directories are rejected.
The example takes the path from its one command-line argument via
`std.os.args_bytes`. It never uses the recording contents to choose a path.

Pass the selected target to code with `platform_native.SaveOutput`.
Call exactly one of `save_new(move target, data)` and
`discard_output(move target)`. A failed write also consumes the target.
There are eight simultaneous grants. Keep calls on the main thread.
The raw FFI is a trusted host boundary. Do not expose it to untrusted code.
Read-only `AssetFiles` and clipboard effects do not grant save access.

Selection pins the parent directory with the existing no-follow Bloodshot
directory helper and creates a mode 0600 anonymous file with Linux
`O_TMPFILE`. The fixed directory identity survives renaming. Finish
writes and syncs the file, then uses `linkat(AT_EMPTY_PATH)` to publish it
only if the final name is absent. Discard closes both descriptors without
publishing. These calls are synchronous. Schedule them outside
latency-sensitive input polling. Existing files and symlinks are never
replaced. Trust the chosen storage and its mount topology. Directory
metadata is not synced, so successful publication does not guarantee
survival of sudden power loss.

Unsupported filesystems or kernels may reject selection or publication.
No named temporary file fallback is used. Other native targets return
Unsupported. The read-only asset root and Windows experimental reads
are independent. Upstream [reuse details](../platform-only/reuse.json)
cover the directory and close helpers. The fork-specific anonymous
publication path avoids an externally visible staging name.

### Browser

Create `attachExports()` from [host.js](../../backends/platform-web/host.js).
Call `routes()` for `save_picker` and `download`. In a trusted click or
nonrepeating keydown, immediately call `download(event, name, bytes)`
or `await saveAs(event, name, bytes)` with a leaf name and Uint8Array.
The adapter snapshots the data before the first await, so callers may
reuse the WASM buffer. Save As requires a secure context. The user can
choose an existing file and authorize replacement in the browser dialog.
The application never remembers the handle.

`cancel()` invalidates the current picker transaction. Page hide also
invalidates it. `close()` invalidates work, detaches listeners and revokes
remaining object URLs. Cancellation cannot dismiss an OS dialog, interrupt
a stalled browser promise or reverse a commit already submitted to
`writer.close()`. Before commit, invalidated writes are aborted when
the current operation settles. A browser may already have created an
empty file when a new name was chosen. The adapter rejects concurrent
requests with Busy. A new attempt requires a fresh gesture.

Decode status with `platform.save_result(status, expected)`. A nonnegative
result must equal the expected byte count. −10 means DownloadRequested.
Other negative codes are −1 Failed, −2 Invalid, −3 Missing, −4 Denied,
−5 Closed, −6 Unsupported, −7 Busy, −8 Cancelled, −9 TooLarge and −11
Exists. Consume only explicit Saved outcomes as confirmed writes.

### Timing and test coverage

`input.rebase_recording(mut bytes, epoch_ns)` returns the elapsed span or
None. It verifies the entire recording, including order and overflow,
before any mutation. Empty streams have zero span. Native SDL2 timestamps
wrap every 2^32 milliseconds. The adapter accepts an age up to 2^31−1 ms.
Ambiguous or future samples use arrival time, and backwards samples clamp
to the prior timestamp. Queue order breaks ties.

`../platform-only/check-native.sh` checks cancellation, occupied names,
symlinks, grant exhaustion, size limits and a renamed parent in a private
Linux directory. The headless fake exercises rejection without mutation.
`./run.sh check` drives the native CLI, real Chromium downloads and the
file-input chooser. A controlled picker supplies a real writable file
handle in a disposable Chromium origin. The test exercises commit, denial,
busy, cancel and abort. It does not validate the OS save dialog. Production
code never opens origin storage itself.
