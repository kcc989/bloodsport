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
The Save As path retains no handle after completion.

`cancel()` invalidates the current picker transaction. Page hide and freeze also
invalidate it and clear the selected handle. New requests require a
live page and another gesture. Picker blur alone does not revoke a save.
`close()` invalidates work, detaches listeners and revokes
remaining object URLs. Cancellation cannot dismiss an OS dialog, interrupt
a stalled browser promise or reverse a commit already submitted to
`writer.close()`. The adapter reports the submitted close result,
even if it fails after cancellation.
Before commit, invalidated writes are aborted when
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

## Replace an existing recording explicitly

Create-only remains the default. To deliberately replace a recording,
choose an existing absolute .bsir path and pipe a different valid recording
to the separate command. The first command below **replaces the old
contents**. Use a disposable copy when trying it. The second reloads it.

```sh
./run.sh replace "$PWD/relative.bsir" < session.bsir
./run.sh replay keys.bsip relative.bsir
```

This independent example validates both the previous and incoming BSIR
streams (at most 16,400 bytes each). It refuses missing files and unrelated
formats. It cannot tell whether a valid old recording belongs to the same
bindings. Choose the corresponding profile when replaying.

On the web, choose **Choose recording to replace…**, review the selected
filename and size, and click **Replace selected recording** to commit a
snapshot of the current session. **Cancel save** discards the selection.
The ordinary download buttons do not use the replacement route.

### Native ownership and limits

Grant `platform_native.ReplacePicker` and `ReplaceOutput` only to code
that can deliberately inspect and replace an existing file. These are
separate from create-only permissions. Check `replacement_available()`.
Use `select_existing(path, mut previous)`. Selected transfers a one-shot
target and a valid prefix length. Inspect the prefix and call exactly one
of `discard_replacement(move target)` or
`replace_existing(move target, data)`. Every commit attempt consumes its
target. Changed means the application should reselect and inspect again.
CleanupRequired means the exchange already committed and the directory
needs inspection. Never automatically retry that outcome.

The Linux route pins the parent, opens a caller-owned writable regular
file without following links, rejects multiple hard links and takes a
nonblocking advisory exclusive lock. A successful selection holds the lock
until it is consumed. Eight simultaneous selections are supported. Old and
new data are bounded to 16 MiB. A private, exclusive sibling file is staged
using the pinned Bloodshot `bs_proj_dir_open_file` helper with create_excl=1,
synced and exchanged atomically using RENAME_EXCHANGE. There is no
truncate-in-place or create-on-missing fallback. Open readers keep their old
descriptor, while new readers see the new inode. Permissions on the new
file are at most 0600. ACLs, extended attributes and other old inode metadata
are not carried across.

Use a trusted, stable directory and cooperating writers. The adapter checks
the observed identity, size and change time again before exchange. Those
checks cannot prevent a hostile writer from changing a directory entry in
the final interval. Atomic exchange provides complete-file visibility, not
a compare-and-swap across unrelated writers or power-loss durability.
A crash or failed cleanup can leave a private .bs-stage- sibling. Inspect
it before removal. Status −12 indicates a conflict, −13 indicates a
committed exchange with a residual cleanup problem. Other negative codes
use the save table above. Use `platform.replace_result` to decode them.
The headless equivalent compares the supplied old bytes before copying
into caller-owned storage.

An experimental macOS RENAME_SWAP implementation is disabled by default.
Only its C translation unit was cross-compiled to an arm64 object. No
macOS linking, runtime or filesystem behavior has been verified. Reproduce
from the repository root with Zig 0.14.1.

```sh
zig cc -target aarch64-macos -std=c11 -Wall -Wextra -Werror \
  -DBS_EXPERIMENTAL_APPLE_REPLACE -c backends/platform-native/files.c -o files-arm64.o
```

### Browser ownership and limits

When `routes().replace_existing` is available, call
`selectExisting(event, capacity)` directly from the first trusted gesture.
The adapter uses a single-file open picker and returns a copy of the bytes.
Reject invalid contents with `cancel()`. On a second trusted gesture call
`replaceExisting(event, bytes)`. The adapter requests read/write permission
where required, compares the selected bytes and modification time before
writing and before closing the staged stream, and aborts on observed
conflict. Cancellation, page hide or close invalidates the pending selection.
Only a fresh selection can authorize another replacement. The browser
controls its own locking, commit and durability guarantees.

The Chromium test supplies a controlled picker and a real file handle in a
disposable origin. It verifies cancellation, page hide, synthetic gesture
denial, invalid old bytes, changes after selection, commit and replay.
Native OS picker dialogs have not been exercised.
