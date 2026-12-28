# Offline texture cooking

The portable package consumes caller-owned bytes. The optional
[cook_texture.py](cook_texture.py) host adapter uses
[Pillow](https://pillow.readthedocs.io/en/stable/about.html#license)
(tested with Pillow 13.0.0, libjpeg-turbo 3.2.0 and zlib 1.3.1).
The Python adapter is available in the repository. The Blood-only source
archive includes the reader and encoder. No URL resolution or implicit
network access is performed.

From the repository root with Pillow installed, supply a local file and
a new directory. The test script needs Blood 0.0.25 and Node.js (tested with 24.22.3).

```sh
python3 packages/assets/cook_texture.py input.png cooked
python3 packages/assets/cook_texture.py input.png next --reuse cooked
examples/assets/texture.sh
```

The optional `--reuse` directory must be a trusted previous texture or
combined skin output. A hit requires an exact canonical manifest match,
including the source, decoder versions, dependency key, dimensions and
artifact SHA-256. The cooker also checks the embedded pixel digest and
all BMAS header fields. On a hit Pillow still inspects the encoded image
but skips conversion to RGBA. Missing, stale, noncanonical or damaged
records are rebuilt. Cache files stay unchanged. Limit reads to regular
local files from a trusted producer. Digests do not authenticate a cache.

For an application service, import `cook_texture` from `packages/assets`
and call `artifact, manifest = cook_texture.cook(encoded_bytes)`. The input
may come from a mapped file, an embedded image range returned by
`assets.load_scene`, or another caller-selected transport. The caller
chooses storage, dependency invalidation, loading policy and scheduling.

* The output directory contains `texture.bmas` and `manifest.json`.
  BMAS v1 kind 3, caller format 1, stores tightly packed top-first
  straight-alpha RGBA8. Pixel data starts at byte 64. Decode preserves
  image orientation as stored. No EXIF transformation, color-profile
  conversion, resizing, mip generation or GPU compression occurs.
* Pass the original encoded image, JSON and BMAS bytes to
  `assets.verify_cook` to check dimensions, schema, source and artifact
  SHA-256 and the decoder-dependent cache key. Compare
  `assets.texture_key(source, expected_decoder)` to the manifest's
  dependency hash when invalidating across host upgrades. Cache keys use
  the Bloodshot generator name `bloodsport.rgba8`, schema 1, decoder
  identifier and lowercase hex source digest. Treat manifests as trusted
  build metadata. These checks do not authenticate their origin.
* At runtime, `assets.load_texture` checks the header, payload hash,
  dimensions and layout without decoding the source. Keep the BMAS bytes
  alive while using `file[view.offset..view.offset+view.length]`.
  `assets.cook_rgba` produces the same BMAS layout directly in Blood.
  The example checks compatibility with `gfx.fits_texture`. Alpha blending
  and selection of sRGB or linear sampling are renderer decisions.
* The adapter accepts still PNG and JPEG up to 32 MiB encoded, 8192 per
  dimension and 16,777,216 pixels total. PNG depth is at most 8 bits per
  channel. CMYK, animated and high-bit-depth inputs are unsupported.
  Allow memory for decoder scratch and intermediate copies as well as the
  64 MiB maximum raw payload. Use a maintained decoder build.

The [native check](../../examples/assets/texture/main.blood) compares
Python and Blood outputs byte for byte, checks straight alpha, and tests
stale input and metadata. The [WASM check](../../examples/assets/texture/check.mjs) uses Node to validate both images and reject corrupt payloads. With the [hash-checked BoxTextured GLB](../../examples/assets/README.md)
at `target/assets/BoxTextured.glb`, run
`examples/assets/texture.sh --box` to additionally inspect the scene,
extract its encoded PNG, cook it and validate the 256×256 texture.
No network access is required by either command.

Source reuse is verified against Bloodshot
9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96,
`src/host/io/asset_cache.blood` (MIT, copyright 2026 Anomaly).
The adapter directly compiles the BMAS encoder, verifier and cache key
operations. Filesystem caching and eviction are outside the SDK reader.

## Optional color mip levels

After `load_texture`, use `assets.mip_layout(width,height)` to budget an
upload buffer. It returns a u64 byte count and a u32 level count. The
limits are 8192 per dimension and 16,777,216 pixels. Allocate distinct
storage for that many bytes. Call
`assets.rgba_mips(width,height,rgba,srgb,mut out)` with the exact
base-level slice, excluding the BMAS header. The builder writes the
original level followed by tightly packed smaller levels to 1×1. Each
dimension halves with floor rounding and a minimum of one. Bytes beyond
the reported size stay untouched. This does not change BMAS or its
manifest. If caching uploads, include the color-space choice and
filter implementation version in your cache key.

Pass true for sRGB colors and false for linear colors. The filter
averages each preceding level in linear light with straight alpha
converted to premultiplied values during accumulation. It accounts for
fractional edge coverage on odd dimensions. Output is straight alpha,
with zero RGB for fully transparent reduced texels. Each level is
quantized to RGBA8 before the next reduction. Color thresholds use
f32 sRGB conversion. Alpha stays linear. This filter is for individual
color images. It does not isolate atlas tiles, preserve cutout coverage
or normalize vector data such as normal maps.

Use `gfx.sampled_texture` with `gfx.MipChain` and the returned level
count. Select `.SRGB8` for sRGB or `.RGBA8` for linear. The builder
uses caller storage and no heap allocations. Schedule large builds at
load time or offline. The [example](../../examples/assets/texture/main.blood)
checks exact graphics command bounds. Run
`examples/assets/texture.sh --box` with the pinned BoxTextured GLB to
compare all nine levels (349,524 bytes) between native and Node WASM
and check each reduction against an independent JS reference within
one byte value per color channel. These checks stop at the upload
command and do not measure GPU sampling.
