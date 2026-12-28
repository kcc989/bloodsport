# Install a standalone physics project

Try the [jump regression exercise](JUMP.md) for a scripted
source-kit edit, cross-host replay and verified repair.

Use a trusted SDK checkout on Linux x86-64. Install Python 3.10+, Clang
and wasm-ld (tested with LLVM 19), Git, curl, shasum and tar.
For the interactive client use a WebGPU browser.

```sh
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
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
`platform_web`. The registry resolves bbox3d and `platform` transitively. The web
input adapter and shader sources come from the archive. The
editable scene, inspection hooks and build helper come from the trusted
CLI. Use matching revisions. The installer audits against the archive
before publishing the project. The generated build checks every SDK file
against the selection digest in `bloodsport.json`. This detects accidental
damage. The reference for an independent audit is the trusted archive.

Physics and its engine, bbox3d, are Blood packages. They compile into the
application, so there is no separate solver file.

| Target | Export |
| --- | --- |
| Linux | `libscene.so`, `scene.h` |
| Browser | `scene.wasm`, HTML, JS, shader and notices |

Both directories include `solver-build.json`. Check the kit revision,
tool versions and the application SHA-256 values. Host toolchains
and paths can affect compiled bytes. Preserve upstream notices and
review distribution terms before sharing artifacts.

## Recover from a failure

- If the installer reports unavailable packages, repack with `--with-hosts`.
  A failed selection leaves the requested project directory unused.
- If verification reports a missing or changed SDK file, run the archive
  audit above to identify it. Create a fresh project from the same archive,
  then transfer your application edits. Keep the old project until you
  verify the repair. Avoid editing checksums. Re-record build-specific checkpoints after changes.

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
