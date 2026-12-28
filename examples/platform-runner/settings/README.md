# Save and restore one binding

Run here with Blood 0.0.25. Each invocation stages a separate workspace.
The [model](model/profile.blood) uses only input and platform. It accepts
one global action numbered 1 and a physical A–Z key. It saves a 68-byte
BSIP 2.1 profile inside a 184-byte two-generation settings file. The
example makes no automatic writes or network requests for user data.

## Linux

Use a fresh directory. The update command deliberately replaces its
selected .bsc file after inspecting it.

```sh
dir=$(mktemp -d)
./run.sh new "$dir/keys.bsc" A
./run.sh update "$dir/keys.bsc" K
./run.sh restore < "$dir/keys.bsc"
./run.sh profile < "$dir/keys.bsc" > "$dir/key.bsip"
head -c 100 "$dir/keys.bsc" | ./run.sh restore
```

Expect `Ready generation 2 key K` and then `Recovered generation 1 key A`.
The pipe simulates an interrupted transfer without modifying the original.
To upgrade an application's legacy one-row BSIP 1.0 profile, run
`./run.sh migrate "$dir/upgraded.bsc" < old.bsip`. Migration is create-only.
Chords, extra rows, unsupported keys and unrelated actions fail validation.
The parent two-view runner has its own multi-row schema.

The [CLI](cli/main.blood) uses the existing Linux [save and replace
effects](../EXPORT.md). Paths must be absolute. Use a trusted local directory
with cooperating writers. Existing readers keep the old inode during an
atomic exchange. Publication does not guarantee survival of power loss.
A cleanup warning means the exchange already committed. Inspect leftover
staging files before continuing. The native package requires SDL2 development
files even though this CLI never opens a window. No other OS was exercised.

## Browser

Run `./run.sh web` with Clang, wasm-ld and Python, then open
http://127.0.0.1:8080. Change the key and press it. Choose **Download copy**,
then **Restore a copy** with the downloaded file. Remap and repeat. Browser
downloads are requests. Only a validated restore or successful Save As
advances the confirmed copy. Unsupported buttons are disabled. Denial and
cancellation never trigger another save. Save As may overwrite a file
chosen in the browser dialog. Prefer a fresh name for an independent backup.
Browser storage and commit guarantees depend on the provider. This app
never asks for access to a whole directory or stores settings on page load.

## Reuse the portable helpers

1. Choose nonzero u32 application and schema IDs and a fixed payload size
   of 1–8,388,584 bytes. Allocate `platform.config_size(layout)` bytes.
   Keep a separate prior file, payload and staging buffer. Use a pure
   `fn([u8])->bool` validator for application rules.
2. Call `platform.inspect_config(layout, bytes, valid)` before installing
   data. On Ready, slice from offset for exactly layout.payload bytes.
   A recovered result means only one record passed. Report that to the
   user. Restoring alone never repairs or overwrites storage.
3. Call `platform.stage_config(layout, prior, payload, valid, mut dst)`.
   Pass None only for explicit creation. Pass Some even for an empty
   existing file. Ready returns the new offset and generation. Its
   recovered flag reports use of a single surviving prior record.
   Failure leaves dst untouched. Publish the full staged image through
   a selected host effect and check its result separately.
4. Keep the previous confirmed copy until publication succeeds. A generation
   number alone cannot detect concurrent edits. Use the host's conflict
   checks or coordinate a single writer.

Each record stores ASCII BSC1, application u32, schema u32, generation
u64, payload and IEEE CRC-32 over all preceding record bytes. Integers
are little endian. A new image duplicates generation 1. Updates retain
the previous good record first and append its successor. An intact foreign
header yields Incompatible. Inconsistent generations yield Conflict.
Exhausted prevents u64 rollover. Invalid covers bad sizes or no usable
record. A truncated final record can be ignored only with a valid first
record. Recovery may roll back a change. CRC detects accidental damage
and provides no authentication. Both copies contain readable settings.

## Verification

`./run.sh headless` uses no SDL or display and tests the caller-owned
fake including stale and denied writes. On Linux, `./run.sh check` adds
the CLI and local Chromium with Python Playwright. Set CHROMIUM for a
different executable. It caps Linux writes at 100 bytes, checks existing
readers and clean staging, compares browser and native files byte for byte,
and exercises invalid profiles, interrupted browser writes and denied
permission. The Chromium test supplies picker outcomes and a real writable
stream in disposable origin storage. It does not operate an OS dialog.
The existing host and Bloodshot reuse details are [recorded here](../../platform-only/reuse.json).
