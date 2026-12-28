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

The last command tests archive reproducibility, selection, invalid kits
and a [standalone client](../scripts/check-sdk.sh). Its only dependency
is `platform`. A 45 ms poll at 50 Hz reports two periods and a 15 ms wait.

For a complete example, [Probe](../examples/probe/README.md) builds
an independent application from a selected installation and compares
native and browser results.

## Install selected packages

From the SDK checkout, use the archive above and a fresh destination
directly under the application workspace. For an existing project set
`project` to its root and skip the directory creation step.

```sh
project=$(mktemp -d)
python3 scripts/sdk.py "$dest/kit.tar.gz" --install "$project/sdk" \
  --package animation --package assets
(cd "$project/sdk" && sha256sum -c SHA256SUMS)
```

The command prints paths for the application's `workspace.blood` members.
This pair shares one dependency. For an application in `app/`, include
these members alongside any existing ones.

```blood
Workspace {
    toolchain: "0.0.25"
    members: ["app", "sdk/packages/animation", "sdk/packages/assets",
              "sdk/backends/bloodshot-core"]
}
```

Declare the packages you call directly in `app/package.blood`, for example
`deps: [Dep { name: "animation" }, Dep { name: "assets" }]`. Run
`blood check` from the application workspace. The installer never edits
application files. Omit `--package` to install all seven public libraries
with their internal dependencies. Keep the notices in the installed tree.

The archive includes `sdk.lock.json` format 1 with the Git revision, Blood
version and package graph. The installed lock adds the archive digest and
requested roots. The installer compares manifests to the lock using Blood
0.0.25, rejects FFI packages and refuses existing destinations. For an
upgrade, install into a sibling directory, compare locks, change the member
paths and run your app tests. Package versions alone do not guarantee API
or binary compatibility. Kits predating format 1 need repacking.

## Select packages

After bootstrap, query the current checkout from the root with
`tools/cli/bloodsport api --package input --symbol input.decode`.
The [CLI](../tools/cli/README.md) reports the public signature, file,
capability grants and dependencies as JSON. Use `--workspace` for a
different project.

These are experimental APIs. Click a package to inspect source, types and
tests. The first seven directories are in the local kit. The last two require
separately built implementations from the checkout.

| Package name | Selected calls | Dependencies and host obligations |
| --- | --- | --- |
| [bs_math](../packages/math) | `Transform3D.inverse`, `perspective`, `Ray.intersect` | Pure f32 math. Y up, right-handed, camera forward −Z. |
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
