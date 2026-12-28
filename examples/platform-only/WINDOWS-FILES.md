# Rooted asset reads on Windows x64

**Experimental.** The Windows adapter, C smoke test and Blood host were
cross-linked for x64. Windows execution, ABI compatibility and filesystem
enforcement on NTFS remain unverified. The platform-independent path
grammar test runs on Linux. Do not rely on this adapter as a security
boundary for untrusted writers or storage.

## Using the service

Use the existing [Blood asset reader](tests/read.blood.in) and grant
`platform_native.AssetFiles` separately from the window service. The
application chooses the directory to trust. `open_assets` accepts a local
drive path such as `C:\Demo\assets`, a relative directory such as `assets`,
or `.` for the current directory. Only use a trusted current directory,
drive mapping and local volume. Keep the root tree stable during reads.
Avoid UNC, DOS device paths, network drives and drive-relative names.

After opening the root, pass relative UTF-8 keys such as `models/ship.bin`.
Do not pass an absolute path or combine a key with the root string.
The common limits are 4096 UTF-8 bytes per key and 255 per component.
The Windows policy additionally rejects malformed UTF-8, streams, device
aliases, empty names, dot components, control characters, wildcard
characters and names ending in spaces or periods. Keys use forward
slashes. The selected mount can also use backslashes.

The Windows implementation opens the trusted drive, then calls
`NtCreateFile` for one component at a time relative to an already opened
directory handle. It requests `OBJ_DONT_REPARSE` and
`FILE_OPEN_REPARSE_POINT`, inspects the returned handle and rejects
reparse attributes, including junctions, symbolic links and cloud
placeholders. Parent handles stay open without delete sharing during the
walk. Reads use the checked disk handle and reject files whose link count
is not one. There is no fallback to concatenated paths. An unavailable
native API or unsupported flag set returns Unsupported or a failure.
Readers can also fail on incompatible share modes or insufficient ACLs.
This does not isolate malicious volume mappings, privileged changes or
concurrent mutation.

The bounded stream owns a duplicate root. Closing the mount does not
invalidate work already started. A worker publishes one chunk at a time.
Cancellation wakes a waiting producer and suppresses late output. Release
every request, even after cancellation. Release joins the worker and can
wait for in-flight OS calls. The API provides no file writes.

`begin_read_at(root,key,limit,start)` checks the whole file against the
limit before validating the unsigned offset. Past EOF yields InvalidOffset
and exact EOF completes without data. The worker uses `SetFilePointerEx`
on the same synchronous handle it checked and reports an I/O failure if
the returned position differs. No prefix is read or verified. Verify the
assembled content before use. A zero start retains the original read path.

Bloodshot's pinned `src/project_posix.h` contains the POSIX read helpers.
No corresponding Windows handle-relative implementation was found there.
The [Windows adapter](../../backends/platform-native/files_windows.h) uses
Windows system APIs and introduces no third-party runtime dependency
beyond the target C runtime. See [build provenance](reuse.json).

## Reproduce

On Linux, run `examples/platform-only/check-native.sh` for the common path
fixtures. Follow the [Windows cross-link instructions](README.md#experimental-windows-x64-cross-link)
to build `target/platform-win64/files.exe`. The build checks PE imports.
That check does not run the executable.

On Windows 10 or 11 x64, copy files.exe and check-windows-files.ps1
to a trusted local NTFS working directory. Run the following in PowerShell.

```powershell
.\check-windows-files.ps1 -Probe .\files.exe
```

The script creates a disposable tree with a junction and hard link to a
sibling fixture. It tests normal and undersized reads, invalid names,
missing files, directory and link rejection, async limit errors,
cancellation, unaligned restart, exact and past EOF, maximum unsigned
offset, whole-file limit precedence, root lifetime, stale tokens and 164001 ordered
bytes. Expect a success message and exit code zero. Failure to create
either link invalidates the smoke test. The script removes its fixture
after unlinking the junction.
