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
   storage before publishing state. The format has no integrity checksum.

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
