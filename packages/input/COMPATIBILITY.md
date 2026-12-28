# Check a BSIR recording before playback

The BSIR 1.0 frame layout is independent of event tag revisions. Existing
recordings need no rewrite. Set 1 allows tags 1 through 19. Set 2 adds
24 through 28 for [wheel and cancellation](../../examples/platform-only/GESTURES.md).
Tags 20 through 23 belong to native text delivery and are never BSIR input.

1. Exchange `input.recording_version()` and `input.recording_tags()` outside
   the file, or choose a known peer with `input.tag_set(1)` or `tag_set(2)`.
   Unknown revisions return None. A mask uses bit N for tag N.
   `shared_tags(peer_version,peer_tags)` rejects different layout versions
   and intersects supported tags. Zero allows only an empty stream.
2. Call `input.preflight(data,allowed)` on the exact used byte slice.
   Narrow the mask for application requirements with `tag_bit(kind)`.
   Require Ready before borrowing immutable bytes for `recorded` or
   `headless.poll_recorded`. Never skip unsupported events to fit an older
   reader. A missing release could leave a control held.
3. Apply application policy separately. The mask describes decoding, not
   hardware, privileges, user bindings, valid axis ranges or contact capacity.
   Keep profile version, action IDs, context changes, source IDs and device
   assignments with the application. Stage any semantic checks in scratch
   storage before publishing state. Raw BSIR has no integrity checksum.

The scan checks magic, exact version, reserved zero, length, event tags and
nondecreasing timestamps across all sources, even beyond a seek target.
It is linear in records and uses constant space. Bound input size first.
The required mask is complete on Ready and UnsupportedTag. A later clock or
unknown-tag error overrides an earlier unsupported tag. Index is zero-based.
Older readers reject new tags. New readers accept old streams. Future layouts
and unknown tags fail closed. `recording_count` uses the current full mask.

## Browser ABI

Use `bs_web_record_version()` and `bs_web_record_tags(revision)` (zero for
unknown revision). `bs_web_record_preflight(ptr,len,mask,out,5)` writes five
u32 words to separate aligned storage in this order — version, count,
required mask, event index and code. Only status 1 authorizes playback.
The [browser example](../../examples/platform-only/index.html) checks the
selected reader before producing any output. Invalid files never overwrite
the playback totals. The preflight diagnostic buffer is separate.

| Status | Meaning |
| --- | --- |
| 1 | Ready |
| −1 | Malformed framing |
| −2 | Unsupported layout version |
| −3 | Timestamp decreased |
| −4 | Unknown or reserved event tag |
| −5 | Known tag unsupported by selected reader |
| −6 | Wrong diagnostic word count |

## Optional payload rules and checked files

`validate_payloads(data, allowed, policy, accept)` runs preflight before
calling a pure `fn(T, input.Recorded) -> bool` with your policy and each
record in file order. Match Ready(count), Incompatible(report) or
Rejected(index). Check every source even when seeking an earlier time.
Keep bytes immutable and apply events only after Ready. This function has
no host effects and never receives your live action or window state. Keep
stateful checks such as contact limits in a separate scratch pass.

The [standalone reader](../../examples/platform-only/replay/main.blood)
uses source 1 and accepts stick axes 0 through 3 with signed values from
−32767 through 32767. Those are example choices. Raw BSIR playback and
other applications do not inherit them. From the checkout root run

```sh
examples/platform-only/proof.sh pack < input.bsir > input.bsic
examples/platform-only/proof.sh checked < input.bsic
```

Choose a fresh output name. Shell redirection opens it before the program
starts. The browser probe's **Use checked files** checkbox selects the
same mode for new downloads and local inspection. Checked mode requires
the trailer. Raw mode rejects trailing bytes. Neither retries the other.
Both validate the complete file before displaying playback results.

A checked file contains the exact BSIR stream followed by 12 bytes.

| Trailer offset | Value |
| --- | --- |
| 0 | ASCII BSIC |
| 4 | Little-endian u32 version 0x00010000 |
| 8 | Little-endian IEEE CRC-32 over all preceding BSIR bytes, excluding the trailer |

Use `write_checksum` with a separate 12-byte output slice. Invalid framing
or wrong output size leaves the slice untouched. On read, require
`verify_checksum(file)` to return Valid, then pass the slice excluding the
last 12 bytes to `validate_payloads`. The WASM bridge exposes
`bs_web_record_checksum` and `bs_web_record_verify` with success code 1.
Verification returns −1 for missing framing, −2 for an unknown trailer
version or −3 for a checksum mismatch. A valid checksum alone says
nothing about BSIR structure or payload policy.

CRC-32 detects accidental changes. Anyone who can edit a recording can
also recompute it. Use a separate authenticated transport when required.
The implementation uses Blood 0.0.25 `std.hash.crc32`, following
[Bloodshot's PNG validation](../../vendor/bloodshot/src/host/capture/render_resume.blood)
at the [pinned MIT revision](../../examples/platform-only/reuse.json).

For a private recording snapshot with at least 12 extra bytes, call
`finish_checked(mut storage, used, epoch)`. This rebases timestamps and
writes the trailer in place. Zero means failure with unchanged bytes.
`checked_prefix(file, allowed)` returns the raw prefix length only after
checksum and recording preflight succeed. Keep the bytes immutable and
apply any application-specific policy before replay. See the
[Pulse model](../../examples/platform-runner/external/model/pulse.blood).
