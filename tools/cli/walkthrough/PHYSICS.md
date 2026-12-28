# Install a standalone physics project

Try the [jump regression exercise](JUMP.md) for a scripted
source-kit edit, cross-host replay and verified repair.

Use a trusted SDK checkout on Linux x86-64. Install Python 3.10+, Clang
and wasm-ld (tested with LLVM 19), rustup, Git, curl, shasum and tar.
The first locked Cargo build needs registry access unless the crates
are cached. For the interactive client use a WebGPU browser.

```sh
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
rustup toolchain install 1.95.0 --profile minimal
rustup target add --toolchain 1.95.0 wasm32-unknown-unknown
cli="$PWD/tools/cli/bloodsport"
installer="$PWD/scripts/sdk.py"
lab="$(mktemp -d)"
python3 "$installer" "$lab/hosts.tar.gz" --with-hosts
cd "$lab"
"$cli" new launch --template physics --kit hosts.tar.gz
"$cli" doctor --project launch
python3 launch/build.py --target native --test --output native
python3 launch/build.py --target web --output web
python3 "$installer" hosts.tar.gz --audit launch/sdk --package gfx --package input \
  --package physics --package platform_web --gfx-adapter triangle
python3 -m http.server 8000 --bind 127.0.0.1 --directory web
```

Open `http://127.0.0.1:8000/` locally, wait for the triangle to land and
press Space. Stop the server with Ctrl-C. Only serve the exported `web/`
directory. Keep the archive for source audits.

The application owns the scene, stepping and input response. Edit
`launch/app/scene.blood` and the host in `launch/web/`. Try changing the
initial launch speed from 6.8 to 7.25. Repeat the two `build.py` commands
with fresh output paths. You can move `launch/` to another directory or
machine. The generated build script uses its own project directory and
the installed toolchain. It needs neither the SDK checkout nor the kit
archive. Install Blood in a stable tool directory on PATH if removing
the checkout. The optional CLI diagnostics and installer audit still
require their explicit tool paths.

## Verify the build

The CLI installs the triangle graphics adapter, input, physics and
`platform_web`. The registry resolves `platform` transitively. The web
input adapter, shader and solver sources come from the archive. The
editable scene, inspection hooks and build helper come from the trusted
CLI. Use matching revisions. The installer audits against the archive
before publishing the project. The generated build checks every SDK file
against the selection digest in `bloodsport.json`. This detects accidental
damage. The reference for an independent audit is the trusted archive.

The installed bridge lives at `launch/sdk/backends/physics-rapier/`.
The starter pins Blood 0.0.25 and Rust/Cargo 1.95.0. Cargo builds with
`--locked --release` using the installed lockfile, including rapier3d
0.22.0 on the tested revision. The lockfile pins crate checksums.
Builds use `launch/target/` by default. Keep any custom `CARGO_TARGET_DIR`
outside `launch/sdk/` and use a separate clean target when comparing builds.

| Target | Export | How the solver is used |
| --- | --- | --- |
| Linux | `libscene.so`, `scene.h`, `libbloodsport_rapier.a` | The shared library links the static archive. The archive is included for inspection or separate linking. |
| Browser | `scene.wasm`, `solver.wasm`, HTML, JS, shader and notices | The page loads the solver first and provides its exports to the app. |

Both directories include `solver-build.json`. Check the kit revision,
tool versions, Cargo lock digest, Rapier version and crate checksum,
and the actual solver and application SHA-256 values. Host toolchains
and paths can affect compiled bytes. Preserve upstream notices and
review distribution terms before sharing artifacts.

## Recover from a failure

- If the installer reports unavailable packages, repack with `--with-hosts`.
  A failed selection leaves the requested project directory unused.
- For a missing target, run the rustup target command above. Check for an
  overriding `RUSTUP_TOOLCHAIN` and rerun `doctor`. A registry download
  failure can be retried with `cargo fetch --locked --manifest-path
  launch/sdk/backends/physics-rapier/Cargo.toml` using the pinned toolchain.
- If verification reports a missing or changed SDK file, run the archive
  audit above to identify it. Create a fresh project from the same archive,
  then transfer your application edits. Keep the old project until you
  verify the repair. Avoid editing checksums or copying a solver binary
  from another revision. Re-record build-specific checkpoints after changes.

## Repeat the integration checks

With Playwright, Pillow and Chromium installed, set `CHROMIUM` if the
executable is outside `/usr/bin/chromium`. From the same lab directory run

```sh
python3 "$(dirname "$cli")/debug_rewind.py" training --kit hosts.tar.gz
python3 "$(dirname "$cli")/test_portable.py" --kit hosts.tar.gz
```

The [rewind exercise](../REWIND.md) moves the generated project, changes
its launch speed and tests it through the CLI. It builds both targets with
the project-local helper under isolated Python, verifies artifact digests
and compares jump and wait outcomes from the same saved frame. The browser
test checks actual canvas pixels, keyboard events, rejected content and
recovery. It requests SwiftShader. The [kit tests](../test_kit.py) remove
a solver module, check rejection by the archive audit and both build entry
points, then restore the module and repeat the audit.
