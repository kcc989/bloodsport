# Use Bloodsport from another workspace

Start with Linux x86-64 and [bootstrap Blood](../README.md). For a
source-only install, run the following in a fresh checkout. No GPU, SDL,
Rust, npm or Recast download is needed for this path.

```sh
export PATH="$PWD/.tools/blood:$PATH"
dest=$(mktemp -d)
python3 scripts/sdk.py "$dest/kit.tar.gz"
tar xzf "$dest/kit.tar.gz" -C "$dest"
(cd "$dest/bloodsport" && sha256sum -c SHA256SUMS && blood check)
scripts/check-sdk.sh
```

The last command repeats packaging, checks byte equality, extracts both
the manifest and sources, then installs only `platform` in a new application
workspace. It builds and runs a native client and checks its output for
a 45 ms poll at 50 Hz. Copy [that client and its two manifests](../scripts/check-sdk.sh)
to start a project. To add another dependency, copy its directory and
the dependencies below, register each path in `workspace.blood`, then add
a `Dep` by package name to the consuming package. Keep the upstream notices
with the corresponding sources. The application decides when to poll and
how to handle missed periods.

## Select packages

After bootstrap, query the current checkout from the root with
`tools/cli/bloodsport api --package input --symbol input.decode`.
The [CLI](../tools/cli/README.md) reports the public signature, file,
capability grants and dependencies as JSON. Use `--workspace` for a
different project.

These are experimental APIs. Click a package to inspect source, types and
tests. The first six directories are in the local kit. The last two require
separately built implementations from the checkout.

| Package name | Selected calls | Dependencies and host obligations |
| --- | --- | --- |
| [platform](../packages/platform) | `pacer`, `pace`, `support` | Supply monotonic nanoseconds and capabilities. No window required. |
| [input](../packages/input) | `sample`, `reset_edges`, `begin_recording` | Supply events and recording storage. |
| [gfx](../packages/gfx) | `submit`, `indexed`, `visible` | Supply draw buffers. Actual presentation requires a renderer. |
| [assets](../packages/assets) | `load_glb`, `load_scene`, `load_skins` | Register `backends/bloodshot-core` as `bloodshot`. Supply GLB bytes. |
| [animation](../packages/animation) | `sample_locals`, `pack_palette`, `reach` | Also uses `bloodshot`. Supply pose storage and time. |
| [bloodsport.audio](../packages/audio) | `mix_region`, `Ring.new` | Register `vendor/blood/pkg/audio` as `audio` and grant `.Fs` per manifest. Output devices are separate. |
| [bloodsport.nav](../packages/nav) | `path`, `build`, `avoid` | Detour service. Run `packages/nav/build.sh` for native use. |
| [physics](../packages/physics) | `move_capsule`, `checkpoint`, `restore` | Rapier solver. Run `examples/physics/verify.sh` for native use. |

The kit uses committed HEAD, even with local edits. It records the exact
revision in SOURCE.txt and the payload hashes in SHA256SUMS. Use a fresh
output path. The checksums detect accidental changes and do not authenticate
a third-party archive. The kit omits examples, optional helpers, native
libraries, device adapters, tools and compiler. It is a local evaluation
proof. No project-wide license for redistribution has been selected.
See [upstream notices](REUSE.md) before copying sources.

For larger examples compare the [fixed-step headless grid](../examples/custom-world/main.blood),
[scripted courier](../examples/courier/main.blood) and [interactive Relay](../examples/relay/README.md).
Each defines its own data and update order. None imports the optional world package.
