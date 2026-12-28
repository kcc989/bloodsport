# Load preprocessed character assets

[Cooked rig viewer](evidence/cooked.png)

Use the [Studio prerequisites](STUDIO.md) and the same pinned
[CC0 KayKit export](CHARACTER.md). The first run fetches its hash-checked
source if absent. From the repository root run

```sh
examples/rig-view/cooked.sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/rig-view/web
```

Visit http://127.0.0.1:8765/?mesh=cooked or run
`RIG_COOKED=1 examples/rig-view/native.sh --window` with SDL2 and Vulkan.
Use `examples/rig-view/cooked.sh --build-only` to skip the GPU tests.

The build calls the [skin cooker](../assets/COOKING.md) and
[texture cooker](../../packages/assets/TEXTURES.md). The example writes a
single base-color material linking the mesh and texture hashes with a
linear or nearest sampler. The cooked path needs only these five files
under `web/cooked` in addition to the application, shaders and notices.

* `manifest.json`, `mesh.bmas` and `clip.bmas` describe the selected rig.
* `material.json` and `texture.bmas` describe its top-first RGBA8 atlas.

Both hosts pass the same bytes to Blood's [rig_cooked](main.blood).
It checks the manifest, material and BMAS payloads, then runs the same
animation sampling, normal packing and GPU skinning as Studio. The app
owns file selection, 120 samples over 0.8 seconds, and the 1024² material
layout. This adapter targets one merged mesh and its atlas. It does not
implement a general glTF material graph. Supply trusted manifests and bound
the transport separately. The browser checks sizes after download.

The test compares 12 native frames from source and cooked loading byte
for byte, then blocks source GLB and raw RGBA fetches in Chromium. It
compares six visible scene regions against native within one RGB level,
exercises controls and rejects a corrupted clip and unknown filter.
The test configuration uses Linux SwiftShader and 512² shadows.
