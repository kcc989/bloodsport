# Check and export your own skinned GLB

Use a trusted local **binary glTF 2.0** file with embedded resources.
Install Blood 0.0.25, Python 3.10+ and Pillow. Run from the repository
after bootstrap. Choose new directories for the importer and each export.

```sh
examples/assets/import/setup.sh /tmp/my-importer
cd /tmp/my-importer
python3 model.py /path/to/model.glb
python3 model.py /path/to/model.glb --clip 0
python3 model.py /path/to/model.glb --clip 0 --select 2:0 --export character
```

[Setup](setup.sh) builds a host kit from committed HEAD. To use an
existing kit, pass its absolute path as the second argument. Use
`tools/cli/bloodsport kit /tmp/kit.tar.gz --with-hosts` to include the
offline image decoder. The resulting directory runs independently.
The app uses only assets, animation,
Bloodshot core and the offline texture cooker. No graphics device, network,
external file resolver or repository checkout is needed for import.

## Read the report

- **Inventory** lists clip IDs, node and mesh names, skin indices,
  primitives, morph counts, attributes, material slots, UV sets, sampler
  definitions and extensions. Missing sampler fields use profile defaults.
  Inventory alone does not establish compatibility.
- **Probe** with `--clip 0` or `--clip rest` to run the actual installed
  cooker. Select by **node index and zero-based primitive index**.
  Repeat `--select` to combine parts. Use the IDs in the inventory.
  The example `2:0` selects RiggedSimple’s cylinder. Omitting `--select`
  checks every mesh
  primitive in file order across all scenes, including unskinned nodes.
  Each part reports `supported`, `unsupported` with a reason, or
  `unselected`. The report describes cooking only.
- **Export** stages all selected parts and publishes a new directory
  only on success. An existing destination is refused. Exit 0 means
  inventory or successful cook, 1 means incompatible selections, and 2
  indicates invalid input or a tool failure.

For example, with the [pinned Alien file](README.md#authored-normal-and-orm-maps-on-a-skinned-garment),
the exact default rejects nonwhite vertex tints on nodes 3, 4, 6 and 7.
This explicit approximation accepts the original eight meshes.

```sh
python3 model.py /path/to/alien.glb --clip 0 --white-limit .008 --export alien
```

## Load the result

Read `report.json` and follow each supported part's `folder` to its
`manifest.json`, `material.json`, `mesh.bmas`, `clip.bmas` and optional
`morph.bmas`. Follow each `textures` path stem with `.json` and `.bmas`.
Identical source images share files across materials. Authenticate your
catalog and manifests before loading them. Use the
[Blood bundle reader](render/draw.blood) and [browser host](render/view.js)
as integration examples. Keep separate draw groups for incompatible
materials. The [lit viewer](README.md#caller-ordered-opaque-materials)
accepts one shared textured material or up to eight opaque factor-only
ranges.

## Check material compatibility

The CLI uses the schema 3 skin bundle cooker for opaque triangles with up
to four influences per vertex and optional morph weights. These are the
conditions to check before exporting.

| Input | Supported | Rejected |
| --- | --- | --- |
| Material | Default material or OPAQUE core factors | MASK, BLEND, material extensions such as unlit, required extensions |
| Images | Embedded PNG or JPEG | URI references |
| UVs | Identity UV0, including an explicit identity transform | UV1 sampling or a rotated, offset or scaled UV mapping |
| Sampler | Repeat, linear minification and magnification (9729), or unspecified filters | Clamp, mirror, nearest or mipmap filters |
| Maps | Optional base, normal, metallic-roughness and emissive maps | Standalone AO or AO using a different texture index from metallic-roughness |

The pinned **CesiumMan** and **Knight** GLBs use minification filters
9986 and 9987 respectively. The CLI rejects both. The older
[base-image example](README.md#profile-and-checks) handles CesiumMan
without a filtering guarantee. The [Knight preview](README.md#compare-the-installed-lit-and-diffuse-renderers)
explicitly opts into level-zero sampling. Neither example changes the
CLI policy. See the [mannequin example](README.md#caller-ordered-opaque-materials)
for a three-part export that needs `--white-limit .009` with clip 5.

The [full profile](README.md#full-eight-mesh-rig-and-facial-animation)
explains tint error, tangents and morph ordering. The CLI limits source
size to 64 MiB and checks up to 256 parts per invocation. These limits do
not bound total decoded memory or disk use. External JSON glTF, standalone
static meshes and unsupported required extensions need other import paths.
The viewer adds its own limits including UVs in [0,1] and a 0.008 tint
error ceiling (0.009 only in the mannequin example).

## Reproduce the checks

From the checkout, follow the [viewer prerequisites](README.md#render-the-cooked-base-image).
Run `examples/assets/import/render.sh --full-rig` for Alien and
`examples/assets/import/render.sh --lit-base-level` for RiggedSimple.
Both use [the CLI](model.py) and feed its published files to native and
Chromium. The [test harness](render/export.py) also duplicates one
RiggedSimple primitive locally, changes its base factor, and verifies
that both material records survive export and selective rest-pose cooking.
This derivative of RiggedSimple by Cesium is covered by the
[fixture attribution](README.md#profile-and-checks).
