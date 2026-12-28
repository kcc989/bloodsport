# Offline texture cooking

The portable package consumes caller-owned bytes. The optional
[cook_texture.py](cook_texture.py) host adapter uses
[Pillow](https://pillow.readthedocs.io/en/stable/about.html#license)
(tested with Pillow 13.0.0, libjpeg-turbo 3.2.0 and zlib 1.3.1).
The Python adapter is available in the repository. The Blood-only source
archive includes the reader and encoder. No URL resolution or implicit
network access is performed.

## Packed ambient occlusion

**The lit renderer samples AO, roughness and metallic from one texture
with shared UVs and addressing.** It reads linear R, G and B respectively.
Supply `ao.strength` separately as `SurfaceMaterial.occlusion_strength`.
For independently transformed AO, [repack_orm](orm.blood) offers an
explicit, level-zero bake. The caller resolves and decodes both slots.

```blood
let .Some(mr) = file.texture_channel(mesh,part,.MetallicRoughness)? else { return }
let .Some(ao) = file.texture_channel(mesh,part,.Occlusion)? else { return }
assets.repack_orm(mr,ao,width,height,mr_rgba,ao_rgba,mut packed)?
```

Use two top-first linear RGBA8 sources of the same dimensions, up to
16384 per axis. They may share bytes. Supply a distinct output buffer
of exactly `4 * width * height` bytes. Use both channels from the same
primitive. The cooker checks material index, UV set and repeat addressing
on both axes. It preserves GBA and copies AO red into the corresponding
texel. Each axis can flip or translate by a whole number of texels up to
one tile. Metallic-roughness must use the identity transform. An offset
must be exactly texel-aligned after parsing to float32. The cooker rejects
unsupported inputs before writing, including rotation, different UV sets,
fractional shifts and clamp or mirror addressing.

These permutations preserve bilinear filtering across repeat seams at
level zero. The host chooses the sampler. No glTF minification filter is
selected here. Lower mip levels can turn an integer shift into a fractional
one. Validate each level separately if using mips. An incompatible mapping
requires a separate authoring bake or a renderer with independent bindings.
See the [rendered comparison](../../examples/assets/README.md#shading-imported-material-ranges).

## Local texture files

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

## Isolated tiles and tangent-space normals

`assets.tile_mips` extracts a single rectangle from a tightly packed
top-first RGBA8 image. Select `.Linear`, `.SRGB` or `.Normal` explicitly.
Select the whole image and zero padding to filter a standalone normal
map. Use a separate destination for each tile.

```blood
let tile = assets.MipTile { x:32,y:0,width:32,height:32,padding:2 }
let plan = assets.tile_layout(tile)?
if out.len < plan.bytes { return }
let result = assets.tile_mips(64,32,atlas,tile,.Normal,mut out)?
```

The example produces a 36×36 base, then 18×18, 9×9, 4×4, 2×2 and 1×1.
The builder extrudes the nearest edge and corner texels before filtering.
Map normalized tile UVs into the padded texture using
`(padding + uv * tileSize) / (tileSize + 2 * padding)` componentwise,
and use clamp-to-edge. Each plane stays isolated down to its final mip.
This changes the UV layout. Repacking the outputs into one unguarded
atlas can reintroduce bleeding. Check both original and padded dimensions
against the same budgets as `mip_layout`. Pass the original image size to
`tile_mips` and the padded size to `gfx.MipChain`. Include the rectangle,
padding, filter and source digest in application cache keys.

* Both color modes expect straight-alpha bytes. Filtering premultiplies
  in linear light, then converts back to straight alpha. Convert already
  premultiplied inputs first to avoid weighting alpha twice. GPU bilinear
  filtering of this straight output still interpolates RGB and alpha
  separately. Use `.SRGB8` for sRGB and `.RGBA8` for linear.
* Normal mode expects linear RGB XYZ in [0,255] mapped to [−1,1].
  It preserves the original base and green-channel convention. Each
  reduction normalizes inputs, averages with fractional area weights and
  normalizes the result. RGB triples consisting entirely of 127 or 128
  and mean vectors of length at most 1e-8 fall back to +Z. Alpha is
  averaged independently, so zero alpha never discards a normal. Upload
  as `.RGBA8`. Renormalize again after texture sampling in the shader.
* Output is uncompressed. Decode compressed inputs first. There is no
  BC5/ASTC encoder, two-channel Z reconstruction, roughness adjustment,
  cutout coverage preservation or tangent generation. These are CPU
  cooking operations and do not change `gfx.generate_mips` or BMAS.

### Reproduce the sampling check

Use the existing [BoxTextured sample](../../examples/assets/README.md)
(© 2017 Cesium, CC BY 4.0, logo trademark terms apply) and the
[Normal-Tangent Test](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/NormalTangentTest)
by Ed Mackey, © 2018 Analytical Graphics, Inc., CC0. Place the pinned
[normal PNG](https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/NormalTangentTest/glTF/NormalTangentTest_Normal.png)
in `target/assets/NormalTangentTest_Normal.png` beside `BoxTextured.glb`.
The test validates both SHA-256 digests and only reads local files.

Run `examples/assets/texture.sh --sample` on Linux with the texture test
dependencies, NumPy, Python Playwright, Chromium at `/usr/bin/chromium`,
Clang and [wgpu-native 29.0.1.1](../../scripts/wgpu.sh) at `WGPU_HOME`
or the script's default install location. The runner uses the same
Blood command plan and [WGSL](../../examples/assets/texture/sampling.wgsl)
through both public graphics backends. Five bilinear taps per integer
level include clamped corners and interior UVs. The numerical checks
cover each CPU reduction within one channel code, exact native/WASM
payload hashes and readback versus a bilinear reference within 2/255.

The Linux validation run used SwiftShader for both paths, with
`VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json` for native.
All 175 sampled RGBA values matched between wgpu-native and Chromium.
Maximum absolute channel error versus the reference was 0.00000736.
The NumPy reduction check used the previous quantized level as input.
Its worst difference was one code on the 2048×2048 normal texture and
zero on BoxTextured and the synthetic fixtures. These are software
Vulkan results. No physical GPU performance was measured.

## Optional cutout coverage

![Pass masks from raw and coverage-adjusted foliage mip levels](../../examples/assets/texture/coverage.png)

For binary alpha testing, first build the complete color chain with
`rgba_mips(...,false,...)` or `tile_mips(...,.Linear,...)` from **linear,
straight-alpha** RGBA8 bytes. Call `assets.preserve_cutout` once on that
exact output slice. The raw builders never apply coverage correction.

```blood
let report = [assets.CutoutLevel {};14]
let policy = assets.CutoutPolicy { threshold:128,alpha:.Straight,grid:128 }
let layout = assets.preserve_cutout(width,height,policy,mut packed,mut report)?
```

* Set the byte threshold from 1 to 255. A bilinear sample passes at
  `alpha >= threshold / 255`. Use the same cutoff in the shader. A
  threshold of 128 is slightly above 0.5. The square grid ranges from
  1 to 512 pixel centers per side, default 128. It covers the whole
  plane including any padding. For an interior-only target, isolate
  the tile without padding and use clamp-to-edge.
* `.Straight` specifies the **input**. For an already premultiplied
  linear chain, select `.Premultiplied`. All RGB codes must then be
  at most alpha. The pass always emits **premultiplied linear RGBA8**,
  including level zero. It rescales RGB with alpha, clears all channels
  at zero opacity and never promotes a zero-alpha texel. This prevents
  hidden RGB from leaking across filtered cutout edges. Upload as
  `.RGBA8`, sample, discard below cutoff and divide sampled RGB by
  sampled alpha for opaque shading. Use premultiplied blending if
  retaining alpha. Decode sRGB colors to linear before this workflow.
  Do not run this on normal maps or apply it twice.
* Each report gives `before` and `after` pass counts out of `grid²`
  and the chosen multiplier `gain / 256`. The base alpha stays unchanged.
  Each smaller level is fitted separately by bounded binary search
  over gains from 0 to 8 inclusive. It projects the quantized alpha
  after scaling and clipping, retaining the original gain if coverage
  cannot improve. Rebuild from fresh raw bytes when settings change.
  Include the threshold, grid, alpha mode and algorithm version in
  application cache keys.
* This is an allocation-free CPU cooking step. It targets projected area
  at integer mip levels with bilinear filtering. It cannot restore the
  original silhouette, guarantee fractional LOD or arbitrary views,
  or represent partial coverage with one constant texel. Read the
  residual counts before choosing a maximum LOD or fade policy.

The `--sample` check above also generates an original synthetic foliage
card with magenta RGB hidden under transparent pixels. It compares the
search with an independent NumPy projection and tests the GPU pass mask
and sampled color through [WGSL](../../examples/assets/texture/card.wgsl).
The screenshot shows the two binary masks tinted for comparison.

| Mip side | Raw pass count | Adjusted pass count |
| ---: | ---: | ---: |
| 128 | 4386 | 4386 |
| 64 | 4380 | 4382 |
| 32 | 4548 | 4384 |
| 16 | 4708 | 4410 |
| 8 | 4674 | 4340 |
| 4 | 2304 | 4362 |
| 2 | 0 | 4352 |
| 1 | 0 | 0 |

Each row measures 16,384 projected samples at cutoff 128. At 2×2 the
adjusted mip had two passing texel centers yet 26.56% projected coverage,
close to the 26.77% base. The independent 93×93 grid measured 2,232
passing samples versus 2,306 at the base and zero on the raw 2×2 mip.
At 1×1 both versions missed the entire card. Native wgpu and Chromium
WebGPU matched byte for byte on SwiftShader, with zero pass-mask
differences against the CPU reference across 262,144 samples. The
corrected chain and filtered readback contained no red-channel leakage.

## Publishing one mip at a time

Use [the mip index API](mip_index.blood) when the application needs a
small preview before a complete upload. The existing packed RGBA8
payload stays byte-for-byte unchanged. BMAS still represents a single
base image. Store a schema 1 JSON sidecar for the packed upload or
publish its levels as separate files. One slot is one complete mip.

1. After filtering and optional coverage correction, call
   `assets.encode_mips(width,height,encoding,cutoff,packed)`. Pass the
   exact chain, starting with the largest level. Save its returned JSON
   bytes, and pin their SHA-256 in trusted application build metadata.
   Include cooker version, source digest and filter options in the
   application's rebuild key. The sidecar identifies the result.
2. Decode with `assets.read_mips(json,expected_sha256)`, using a lowercase
   hex digest. The reader checks the digest before parsing at most
   4,096 bytes and validates schema, dimensions, encoding, cutoff and
   hash count. Each `hashes[i]` is SHA-256 over only level i. Neither
   this index nor its digest authenticates its own origin.
3. Call `assets.mip_span(index,i)` for exact width, height, byte offset
   and length. The dimensions determine all offsets. For separate files
   use the span at cook time to slice the payload. Leave file names and
   URLs under application control. The [example cooker](../../examples/assets/texture/main.blood)
   writes both layouts in temporary storage for comparison.
4. For staged loading, use `assets.mip_catalog(index,budget,chunk)` and
   the [catalog lifecycle](CATALOG.md). Load only the slots needed.
   For a packed file add the span offset to the requested offset. For
   separate files use the requested offset directly. Supply bytes until
   Ready, then call `take` and publish the owned level. For data already
   held in a caller buffer, `assets.verify_mip(index,i,bytes)` checks its
   length and digest and returns the span without staging a second copy.
5. Upload that level as a new one-level texture using its own dimensions.
   Keep the previous resource alive until verification and upload succeed.
   If a load fails, leave the previous texture published and release the
   failed handle before retrying. Cancel any transport work separately.
   Use a fresh catalog for a new revision and route responses only to
   their original catalog. Budget CPU transport buffers, taken bytes
   and overlapping GPU lifetimes separately.

| Schema 1 encoding | Graphics format | Interpretation |
| --- | --- | --- |
| `linear-straight` | RGBA8 | Linear straight color |
| `srgb-straight` | SRGB8 | sRGB color, linear straight alpha |
| `xyz-normal` | RGBA8 | Signed XYZ stored in UNORM, independent alpha |
| `linear-cutout` | RGBA8 | Linear premultiplied, cutoff from 1 to 255 |

Use cutoff zero for the first three encodings. The caller declares these
semantics at cook time. A digest verifies bytes, not a color-space choice.
There is no automatic sampler selection, compressed payload decoding,
sparse GPU residency, or cross-level filtering between isolated textures.

### Selected-level replay

The `--sample` command above compares each selected texture to the matching
LOD of the fully resident BoxTextured reference. The example accepts
`srgb-straight` only. The full file is used by the cooker and reference
checks, independently of the selected-file delivery test.

| Slot | Width × height | Payload bytes | Browser chunks for this level |
| ---: | ---: | ---: | ---: |
| 5 | 8 × 8 | 256 | 1 |
| 3 | 32 × 32 | 4,096 | 1 |
| 0 | 256 × 256 | 262,144 | 4 |

The index occupied 689 bytes. The first GPU publication needed 945 bytes
of index and texture data, compared with 349,524 bytes for the full chain.
[Native](../../examples/assets/texture/levels.py) uses bounded rooted
platform reads. [Chromium](../../examples/assets/texture/levels.js) uses
the platform selected-file reader and limits chunks to 64 KiB. Each
candidate is checked against truncation and corruption. Browser readback
of the previous resource remains available during failed refinements.
Five bilinear samples per level matched the native full-chain reference
within 1e-5 on SwiftShader. This measures neither network latency nor
physical GPU throughput.

### Optional BC1 for a selected level

The offline [Pillow adapter](cook_bc1.py) encodes one verified RGBA8
level with DDS DXT1 and extracts the contiguous blocks. For example, run
this against the files produced by the texture example in its staging directory.

```sh
python3 assets/cook_bc1.py box/mips.json 0 box/level-0.rgba variant
```

An eligible plane creates a new directory with `color.bc1` and
`color.json`. Record the printed SHA-256 of the latter alongside the
trusted mip index digest. Schema 1 binds the source plane digest,
dimensions and encoding to the compressed byte count and SHA-256.
The cook verifies opacity before discarding alpha. The trusted sidecar
attests that step because a runtime fetching only the blocks cannot
inspect the original alpha. Width and height must be multiples of four.
Nonopaque color, cutouts, normals and unaligned planes produce
`RGBA only` and no directory. Keep their existing interpretation
and shader policy. No gamma or premultiplication conversion occurs.

1. Read the trusted index with `read_mips`. Pass the level, enabled
   device checks, intended sampling usage, caller preference, sidecar
   bytes and trusted pin to [`choose_color_for`](variants.blood). Native code checks
   `wgpuDeviceHasFeature` and the web host exposes `commands.capabilities.bc1`.
   The feature must be requested when creating the device. Missing,
   invalid or stale optional metadata selects the original plane.
2. Read only the selected payload within `plan.bytes`. Require
   `verify_color(plan,data)` before submission. It also rejects BC1
   transparent selectors. On failure retry with preference disabled
   and verify the raw plane independently. Keep the previous resource
   until a verified replacement uploads successfully.
3. Use `gfx.bc1_texture` with `srgb:plan.srgb` or a one-level
   `gfx.sampled_texture` with SRGB8 or RGBA8. The public BC1 command
   supports one standalone level. A smaller mip can be published as
   another standalone texture.

The `--sample` test requests default and BC-enabled devices, checks a
policy override, corrupt blocks, retained GPU output and a 7×8 raw
fallback. On native wgpu and Chromium WebGPU with SwiftShader, five
[fragment samples](../../examples/assets/texture/variants.wgsl) per
texture matched the Pillow-decoded bilinear reference within 0.002
per channel after RGBA8 readback (test tolerance 0.012). BoxTextured
sRGB fell from 262,144 to 32,768 bytes and the synthetic linear 8×8
plane from 256 to 32 bytes, excluding metadata. Maximum five-tap
loss against the original was 0.0223 and 0.0275 respectively.
These measurements cover software rasterization only.

### BC1 sampling checks

Use a fresh `BC1Support` for each device. Set `enabled` from the feature
on the created device and leave the checks false until your application
has evidence for that usage. For example, after checking only sRGB fragment
sampling you can pass the following to the selector.

```blood
let support = assets.BC1Support { enabled:bc_enabled,
    srgb:assets.BC1Checks { fragment:srgb_fragment_passed } }
let plan = assets.choose_color_for(index,level,support,.Fragment,true,sidecar,pin)?
```

With this evidence, `.Compute` and `.Both` still select RGBA, as does
any linear plane. The application decides when to probe and how long to
retain evidence. Clear it after device loss or a change to untested shader
paths. The lower-level `choose_color` only applies the supplied booleans
and metadata checks. Use it for controlled probes or when the application
already applied its own device policy.

Run `examples/assets/texture.sh --sample` with the fixtures above. The
[native](../../examples/assets/texture/variants.py) and
[Chromium](../../examples/assets/texture/variants.js) probes compare five
`textureSampleLevel` taps against the decoded reference before the ordinary
fragment test. Each order uses a fresh upload. Mixed passes share the same
sampled texture within one submission. Both fragment readbacks must pass.
All three compute checks must pass before this example opts into BC1 for
a fourth, compute-only submission. That selected result must also pass.
The tolerance is 0.012 per channel. Both color encodings gave these results.

| Host with BC enabled | Compute only | Compute then draw | Draw then compute | Selected compute result |
| --- | --- | --- | --- | --- |
| Native wgpu 29, Chromium SwiftShader ICD | Fail | Fail | Pass | RGBA passed |
| Chromium 156.0.8078.79 WebGPU, SwiftShader | Fail | Fail | Pass | RGBA passed |
| Native wgpu 29, Mesa llvmpipe 25.0.7 | Pass | Pass | Pass | BC1 passed |

RGBA passed in every order. This isolates an order-dependent discrepancy
on the tested software devices. It does not establish a driver cause or
make a preceding draw a reliable workaround. No physical GPU was tested.
The graphics command API currently exposes only BC1 compression. Keep
alpha and normal maps in their verified RGBA representation.
