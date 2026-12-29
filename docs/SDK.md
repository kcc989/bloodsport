# Use Bloodsport from another workspace

## Install a release

You do not need Git or a checkout. A [release](https://github.com/kcc989/bloodsport/releases)
has one archive for Linux x86-64, Linux arm64 and macOS on Apple silicon. It
contains source code, the `bloodsport` command and a complete kit, `kit.tar.gz`.
You need Bash, curl, tar, shasum, Clang and LLD.

```sh
version=0.1.0  # the version that you downloaded
shasum -a 256 -c "bloodsport-sdk-$version.tar.gz.sha256"
tar xzf "bloodsport-sdk-$version.tar.gz"
sdk="$PWD/bloodsport-sdk-$version"
"$sdk/scripts/bootstrap.sh"
export PATH="$sdk/.tools/blood:$sdk/tools/cli:$PATH"
bloodsport new my-game --template minimal --kit "$sdk/kit.tar.gz"
cd my-game
blood run starter.main
```

`bootstrap.sh` downloads Blood and checks it. The first `bloodsport` command
builds the tool, which takes some seconds. The program prints `ticks=2`.
See the [templates](../tools/cli/README.md#portable-application-starters) for
graphics and physics. To add packages to your own workspace, use
`bloodsport kit "$sdk/kit.tar.gz" --install my-app/sdk --package physics`.

In a release, `bloodsport kit OUTPUT` copies the complete kit, because there is no
Git history to pack. `export-repro` needs a checkout. The tests, the measurement
records and most of the vendored Bloodshot source are only in the repository.

To make a release, run the [Release workflow](../.github/workflows/release.yml) on
GitHub with the new version. It tests the archive and creates a draft. When you
publish the draft, GitHub creates the tag. `scripts/release.sh VERSION FOLDER`
builds the same archive from the current commit.

## Work from a checkout

For an editable project, use the [quickstart](QUICKSTART.md). It includes
a minimal native app, replay debugging, [streaming](QUICKSTART.md#stream-a-route)
and two graphics builds.

Start with Linux x86-64 and [bootstrap Blood](../README.md). For a
source-only install, run the following in a fresh checkout. No GPU, SDL,
npm download is needed for this path.

```sh
export PATH="$PWD/.tools/blood:$PATH"
dest=$(mktemp -d)
tools/cli/bloodsport kit "$dest/kit.tar.gz"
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

## Choose a starting point

For an end-to-end Linux and Chromium check, install the
[Glider prerequisites](../examples/glider/README.md) and run
`examples/glider/run.sh ../my-glider` from the checkout. Choose a new
directory. The launcher builds an external project, tests the app and
leaves the paired captures and `report.json` there. For a smaller
install use the [package matrix](#select-packages).

| Goal | Start here | Extra requirements |
| --- | --- | --- |
| Learn one API without graphics | Run the platform client above, then [select a package](#select-packages) | Blood, Python and Linux build tools |
| Check imported textures and ambient occlusion | [Materials](QUICKSTART.md#imported-materials) | Clang 19, bgpu, Chromium, NumPy, Playwright and Pillow |
| Compare a native and web app after a rule change | [Glider](../examples/glider) | bgpu and Chromium |
| Test a graphics-only project | [Sweep](../examples/glider#compare-a-second-application) | Same graphics tools |
| Explore a physics-only app | [CLI starter](../tools/cli#portable-application-starters) | A browser |
| Build a lit, animated character with a physical jump and sound | [Afterglow](../scripts/conformance/studio) | Glider prerequisites plus NumPy |
| Compare clip changes and planted boots | [Footwork](../scripts/conformance/steps) | bgpu, NumPy and Chromium |
| Play a route with sound | [Relay](../scripts/conformance/relay) | Node and Chromium |

The [platform matrix](VALIDATION.md#platform-compatibility) links to the
tested versions and identifies what each check exercises. These local
projects use trusted code. Preserve upstream licenses and notices. Bloodsport
itself is under the [MIT license](../LICENSE).

## Start with an interactive project

[Install Relay in a new directory](../scripts/conformance/relay) for a
runnable browser project with skinned motion, physics, keyboard and touch
controls, navigation and optional sound. Rebuild it independently with
`./build.sh` in that directory. The installer checks the source lock,
links the compiled WebAssembly interfaces and runs the browser test.
Add `--pressure` after the destination to [benchmark 50 interacting bodies](../scripts/conformance/relay#dense-contact-benchmark) and verify replay across camera changes.

## Choose an independent application

The [service examples](../scripts/conformance/SERVICES.md) build outside
the checkout. Each selects only the dependencies it uses. Choose one
row to keep the toolchain small, or run all four against a single archive.

| Application | Requested roots | Application owns |
| --- | --- | --- |
| [Cooked rig](../examples/assets/client/reader/main.blood) | assets, animation | File transport, cancellation, asset budget and sample times |
| [Pilot](../scripts/conformance/pilot) | bloodsport.nav, physics | Velocity policy, clock and contacts |
| [Edges](../scripts/conformance/edges) | input, gfx | FIFO storage, event order and triangle positions |
| [Audio](../examples/audio/main.blood) | bloodsport.audio | Mixing schedule, WAV encoding and playback test |

## Install selected packages

From the SDK checkout, use the archive above and a fresh destination
directly under the application workspace. For an existing project set
`project` to its root and skip the directory creation step.

```sh
project=$(mktemp -d)
tools/cli/bloodsport kit "$dest/kit.tar.gz" --install "$project/sdk" \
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
application files. Omit `--package` to install all nine portable public libraries
with their internal dependencies. Keep the notices in the installed tree.

The archive includes `sdk.lock.json` format 1 with the Git revision, Blood
version and package graph. The installed lock adds the archive digest and
requested roots. The installer compares manifests to the lock using Blood
0.0.25, rejects FFI packages and refuses existing destinations. For an
upgrade, install into a sibling directory, compare locks, change the member
paths and run your app tests. Package versions alone do not guarantee API
or binary compatibility. Kits predating format 1 need repacking.

## Select helpers independently

Add `--with-extras` when packing to include five optional libraries. The
normal portable installation stays unchanged until you explicitly
select a helper. For example, the following installation contains only
action windows and clock arithmetic.

```sh
work=$(mktemp -d)
tools/cli/bloodsport kit "$work/kit.tar.gz" --with-extras
tools/cli/bloodsport kit "$work/kit.tar.gz" --install "$work/sdk" \
  --package bs_clock --package bs_action
```

| Optional package | Example use |
| --- | --- |
| [bs_clock](../extras/clock) | Bound catch-up ticks and retain fractional time with `advance`. |
| [bs_action](../extras/action) | Accept an event once in a caller-defined `Window`. |
| [bs_replay](../extras/replay) | Fold application-defined state into a diagnostic frame hash. Includes the Bloodshot license. |
| [bs_world](../extras/world) | Allocate generation-checked slots for your own columns. |
| [bs_inspector](../tools/inspector) | Write trace events from an application-defined loop. |

Each works independently. The [isolated test](../scripts/check-sdk.sh)
uses a 10 ms clock and accepts one action in ticks 2–4. It checks the
19, 20, 49 and 50 ms boundaries in native Blood and WASM.

For the [swept sensor helper](../packages/physics/sensing), combine
`--with-hosts --with-extras` at pack time and select `--package sensing`.
This adds `physics` and `bs_action` to the installation. Selecting
`physics` alone omits both the helper and action package. The
[scanner test](../scripts/conformance/sensing.sh) uses the installed
sources to run the existing native and Chromium example. It needs the
[Linux and browser dependencies](VALIDATION.md#reproduce-the-manual-suite).
With Blood on PATH and `CHROMIUM` set to your Chromium executable, run
`scripts/conformance/sensing.sh "$(mktemp -d)/scanner"`.

## Install just the graphics adapters you use

`--package gfx` continues to install all available graphics sources in a
host kit. For a smaller installation add one or more `--gfx-adapter`
arguments to both install and audit. Order and repeated names do not
change the result. An unavailable selection fails before installation.
This narrows the host files only. The Blood package remains intact.

```sh
work=$(mktemp -d)
tools/cli/bloodsport kit "$work/hosts.tar.gz" --with-hosts
tools/cli/bloodsport kit "$work/hosts.tar.gz" --install "$work/sdk" \
  --package gfx --gfx-adapter commands --gfx-adapter shaders
tools/cli/bloodsport kit "$work/hosts.tar.gz" --audit "$work/sdk" \
  --package gfx --gfx-adapter shaders --gfx-adapter commands
```

| Selection | Installed host sources | Consumer |
| --- | --- | --- |
| `native` | Native commands, triangles, indexed lists, lit characters, post-processing, capture and readback in Blood. For lit characters, also select `lit` for the shader. It needs the bgpu packages in your workspace | [Route inspector](../examples/mesh/route/native.sh) |
| `window` | The `native` files, and a device that draws in a window. Also select the `platform_native` package | [Rig window](../examples/rig-view/window/window.blood) |
| `commands` | C and web command execution, capture and readback | [Signal Field](../scripts/conformance/README.md#compute-and-rendering-commands) |
| `shaders` | All public WGSL in the archive, including effects provenance when present | [Field gallery](../scripts/conformance/README.md#compute-and-rendering-commands) uses this with commands |
| `outline` | Depth contours and shadow transfer WGSL | [Beacon](../examples/draw/field/INK.md) uses this with commands |
| `bloom` | Scene-linear bloom header, extraction, reduction, expansion, linear composition, grading and shared shadow WGSL | [Orbit](../examples/draw/field/ORBIT.md) uses this with commands |
| `effects` | Particle, decal and shadow WGSL, sampler regeneration inputs | [Silk](../examples/draw/field/SILK.md) uses this with commands |
| `mesh` | Browser mesh JS and WGSL only | [Installed gallery](../examples/animation/gallery#keep-an-editable-project) |
| `lit` | Native and web skinning, morphs, lighting, shared resources and capture | [Morph frames](../examples/rig-view/FRAMES.md) |
| `indexed` | Native and web indexed lists, shared resources and capture | Indexed rendering |
| `post` | Native and web post-processing, capture and readback | Full-screen passes |
| `triangle` | Native and web triangles, geometry and capture | Minimal draws |

The lock records the selected names in `gfx_adapters` and the exact
paths and digests in `hosts.gfx`. An audit with different choices fails.
Only host kits can supply these files. Portable installs still work with
the same Blood code and a renderer you supply.

## Build two clients from one archive

The [catalog script](../scripts/conformance/catalog.sh) creates two editable
projects outside the repository. Use the [Linux prerequisites](VALIDATION.md#reproduce-the-manual-suite)
for Blood, Clang, Node, Chromium, Playwright and Pillow.

```sh
scripts/bootstrap.sh
export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
work=$(mktemp -d)
scripts/conformance/catalog.sh "$work/catalog"
cat "$work/catalog/player/trace.jsonl"
cat "$work/catalog/art/audit.json"
```

* In `player/`, the platformer owns its update logic and columns. It selects
  only world slots, action windows, replay hashing and inspector traces.
  Feed ten jump flags to `./player` on stdin as a JSON array. A buffered
  jump near landing produces height 4 at tick 9.
* In `art/`, assets and graphics bring in only the shared Bloodshot core.
  The project exercises the texture reader through native Blood and WASM,
  checks the mesh C interface and renders a rotating indexed cube in Chromium.
  The installed `sdk/packages/assets/cook_texture.py` takes an image and an
  output prefix. Pillow is needed only for offline cooking. The portable
  asset reader needs no Python interpreter.

Host kits include browser mesh and post-processing sources under
`sdk/backends/gfx-web`, native Blood renderers under
`sdk/backends/gfx-native` and shared shaders under `sdk/packages/gfx`.
For [Orbit](../examples/draw/field/ORBIT.md#integrating-a-different-scene),
select `commands` and `bloom`. The scene shader stays in the app.
`gfx.bloom_shaders` in Blood and `bloomShaders` in `commands.js` join
the bloom files to the four shaders. [Draw with your own shaders](../packages/gfx/README.md)
is the guide for own shaders, bloom, text and window sizes. To join the
files by hand, prepend `bloom.wgsl` to the extract, reduce, expand and
grade files, and put `shadow.wgsl` first for the grade.
For [Glow](../examples/draw/field/GLOW.md), replace the last stage with
`bloom.wgsl` followed by `bloom_linear.wgsl` for HDR output. Check for
`packages/gfx/bloom_linear.wgsl` in the installed lock under `hosts.gfx`.
Earlier bloom kits only support graded output. Add `effects` for Glow.
To build the complete gallery, select `commands` and `shaders`.

Host packing discovers committed regular, non-executable WGSL directly
in `packages/gfx`. Use a lowercase ASCII letter followed by lowercase
letters, digits, underscores or hyphens and the extension `.wgsl`.
Nested shader paths and links fail packing. The installer derives
`shaders` from the verified archive, so a later checkout cannot silently
add shader files to an old installation. The host lock covers each file.
Verify the archive source separately. Its internal checksums alone
cannot authenticate its publisher.

Keep application shaders in examples. Browser-specific shaders in
`backends/gfx-web` still require explicit registration with their JS
adapter in [`kit_sources.blood`](../tools/cli/app/kit_sources.blood).

For [Silk](../examples/draw/field/SILK.md), the same `--package gfx`
host install contains `particles.wgsl`, `decal.wgsl` and `shadow.wgsl`.
The particle compute pass and the receiver shader use different bindings.
Follow the [binding and upload contract](../examples/draw/field/SILK.md#use-in-another-application)
when composing the passes. The installed `packages/gfx/effects.sources.json`
identifies the upstream revision, source paths, hashes and adaptations.
To verify the sampler from the installed directory, run
`python3 packages/gfx/extract_particles.py | cmp - packages/gfx/particles.blood`.
Its pinned Bloodshot inputs are outside the workspace graph. The generated
sampler itself works in portable kits without the host files.

Repack from the desired commit to obtain these files. Older kits retain
their original contents and grant sets.

## Opt into host adapters

Follow the [Glider walkthrough](../examples/glider/README.md) to build
and compare two independent applications from one archive. The
[indexed conformance example](../scripts/conformance/README.md#indexed-draw-lists-and-recovery)
tests recreating the device with a retained transform hierarchy packet.

Add `--with-hosts` at pack time for texture cooking, graphics, Web Audio or
SDL2. This produces a format 2 source archive. It requires explicit package selection on install.

```sh
external=$(mktemp -d)
tools/cli/bloodsport kit "$external/hosts.tar.gz" --with-hosts
tools/cli/bloodsport kit "$external/hosts.tar.gz" --install "$external/sdk" \
  --package physics --package animation --package gfx
tools/cli/bloodsport kit "$external/hosts.tar.gz" --audit "$external/sdk" \
  --package physics --package animation --package gfx
```

Run the audit before building into the installation. Use the original trusted
archive and repeat the requested packages. The command re-reads the archived
manifests with Blood, repeats dependency resolution in temporary storage,
and compares source, adapter, notice and lock bytes. It reports the lock
as JSON on success. Missing, extra or changed files and symlinks fail the
check. Build outputs also count as extra files. This checks source integrity
and package grants. It cannot authenticate the archive or verify system
libraries. For ABI and execution checks run the conformance examples.

This selects four Blood members including the internal `bloodshot`
dependency. The installed lock also names every selected adapter source
and records its SHA-256. Selecting only `input` installs no hosts.
Selecting `bloodsport.audio` adds the Web Audio modules and stream processor
under `backends/audio-web`. The default kit includes the mixer without
browser modules.
New graphics kits include the [command adapters](../scripts/conformance/README.md#compute-and-rendering-commands)
and the WebGPU lit renderer with its WGSL shader. The [Crossing benchmark](../scripts/conformance/crowd)
adds `assets` to the selection above and loads a CC0 animated mesh. The
benchmark, character, compiler and application rules stay outside the kit.
Older format 2 kits retain their original adapter sets. Kits from before bbox3d,
with Rapier as a host, do not install with this version. Check the locked
paths before using a new host API. The `nav_web`,
`platform_web`, `platform_native` and `audio_sdl` packages
require an explicit `allow_ffi: true` on their dependency. `physics` needs `caps: [.Scheduler]` and no FFI. See the
[Pilot application](../scripts/conformance/pilot/README.md) for a minimal
pair of native and browser manifests. For a nested physics package, follow
the [motion consumer](../examples/physics/character/package.blood) for
relative source paths and transitive grants.

The source archive does not contain bgpu sources. The host zip, compiler,
system libraries and browser remain [external prerequisites](VALIDATION.md).

## Use installed SDL sources

Select `--package platform_native` and `--package audio_sdl` independently
from a host archive. For the same controls without a window,
`--package headless` only needs a portable kit. Two manual Linux checks
exercise existing applications with no checkout copies of their adapters.

```sh
scripts/conformance/hosts.sh pulse
scripts/conformance/hosts.sh lockgate
```

* [Pulse](../examples/platform-runner/external) selects `headless`,
  `platform_native` and `platform_web`. It gets `input` and `platform`
  through those dependencies. Its native and browser applications exchange
  recordings with the CLI. Install Xvfb, xauth and libXtst in addition to
  the [Linux prerequisites](VALIDATION.md#reproduce-the-manual-suite).
* [Lockgate](../examples/lockgate) selects `bloodsport.audio`, `audio_sdl`,
  `bloodsport.nav` and `physics`. Put Chromium on PATH. The check uses a disposable build copy for
  generated solver files, runs the native reference and two Chromium worker
  cycles, then audits the installed files again. Physical output is separate.

## Select packages

List what a particular kit can install before creating an application.
This also works with older archives that lack recent packages.

```sh
dest=$(mktemp -d)
tools/cli/bloodsport kit "$dest/all.tar.gz" --with-hosts --with-extras
tools/cli/bloodsport kit "$dest/all.tar.gz" --inventory
```

The JSON report verifies the archive checksums, host lock and package
metadata with Blood. Read `selectable` for valid `--package` arguments,
`packages` for paths, dependencies and grants, `hosts` for bundled adapter
groups and `gfx_adapters` for graphics selections. These describe source
availability. A separate build exercises native libraries and devices.

After bootstrap, query the current checkout from the root with
`tools/cli/bloodsport api --package input --symbol input.decode`.
The [CLI](../tools/cli/README.md) reports the public signature, file,
capability grants and dependencies as JSON. Use `--workspace` for a
different project.

These are experimental APIs. Click a package to inspect source, types and
tests. A complete archive has 26 packages. The first ten roots below and
their two supporting packages (`bloodshot` and `audio`) ship in the portable
kit. Add `--with-hosts` for the next eight, `--with-extras` for the
[five helpers](#select-helpers-independently) and both for `sensing`.
Selecting one package installs its dependency closure. No core package
requires the helper world, a particular application or a loop.

| Package name | Selected calls | Dependencies and host obligations |
| --- | --- | --- |
| [bs_math](../packages/math) | `Transform3D.inverse`, `perspective`, `Ray.intersect` | Pure f32 math. Y up, right-handed, camera forward −Z. |
| [bs_scene](../packages/scene) | `resolve`, `relative_to` | Caller-owned transform hierarchy. Depends only on bs_math. |
| [platform](../packages/platform) | `pacer`, `pace`, `support` | Supply monotonic nanoseconds and capabilities. No window required. |
| [input](../packages/input) | `sample`, `reset_edges`, `begin_recording` | Supply events and recording storage. |
| [gfx](../packages/gfx) | `submit`, `indexed`, `visible` | Supply draw buffers. Actual presentation requires a renderer. |
| [assets](../packages/assets) | `load_glb`, `load_scene`, `load_skins` | Register `backends/bloodshot-core` as `bloodshot`. Supply GLB bytes. |
| [animation](../packages/animation) | `sample_locals`, `pack_palette`, `reach` | Also uses `bloodshot`. Supply pose storage and time. |
| [bloodsport.audio](../packages/audio) | `mix_region`, `Ring.new` | Register `vendor/blood/pkg/audio` as `audio` and grant `.Fs` per manifest. Output devices are separate. |
| [headless](../backends/headless) | `poll`, `poll_recorded` | Replay caller-supplied events with `platform` and `input`. No SDL dependency. |
| [bbox3d](../packages/bbox3d) | `World.new`, `World.step`, `World.cast_ray` | Physics engine in Blood. Grant `.Scheduler`. No host library. |
| [platform_native](../backends/platform-native) | `create`, `poll_any`, `close` | SDL2 development files, `platform` and `input`. Includes native window, file and export sources. |
| [audio_sdl](../backends/audio-sdl) | `open`, `Device.submit`, `Device.close` | Linux SDL2 output. Select `bloodsport.audio` separately for the mixer. |
| [bloodsport.nav](../packages/nav) | `bake`, `Mesh.plan`, `avoid` | Navigation in Blood for native and browser. Also uses `bnav`. No host library. |
| [nav_web](../backends/nav-web) | `bs_web_nav_restore`, `bs_web_nav_query` | Navigation for a page without Blood code. A Blood game uses `bloodsport.nav` in the browser too. |
| [platform_web](../backends/platform-web) | `attach`, `Kind` | Browser events. Includes `platform` and `input`. Selecting those two alone omits the web adapter. |
| [physics](../packages/physics) | `move_capsule`, `attach_spring`, `attach_rope`, `checkpoint`, `restore` | Physics for games on bbox3d. Grant `.Scheduler`. Try the [standalone constraint checks](../scripts/conformance/README.md#physics-without-a-renderer) or `examples/physics/verify.sh` for native use. |
| [character](../packages/physics/character) | `advance`, `axis_velocity`, `turn` | Select `character` in a host kit. Only physics is pulled in. [Run the installed tests](INTEGRATION.md#nested-package-boundaries). |
| [physical_pose](../packages/physics/rig) | `bind`, `Rig.targets` | Body to skeleton mapping with `physics`, `animation` and `bloodshot`. No controller, asset loader or renderer required. |
| [sensing](../packages/physics/sensing) | `open_indexed`, `scan` | Requires physics and the optional action window. Include both hosts and extras when packing. |

The kit uses committed HEAD, even with local edits. It records the exact
revision in SOURCE.txt and the payload hashes in SHA256SUMS. Use a fresh
output path. The checksums detect accidental changes and do not authenticate
a third-party archive. The default kit omits examples, optional extras, compiled
libraries, system drivers, tools and compiler. Format 2 includes selected
adapter sources only. Bloodsport is under the [MIT license](../LICENSE),
which each kit and installation contains. Keep it and the
[upstream notices](REUSE.md) with copies of the sources.

For larger examples compare the [fixed-step headless grid](../examples/custom-world/main.blood),
[scripted courier](../examples/courier/main.blood) and [interactive Relay](../examples/relay/README.md).
Each defines its own data and update order. None imports the optional world package.
