# Build Relay outside the repository

This walkthrough installs selected SDK packages and copies the existing
[Relay](../../../examples/relay) application to a new directory. You can
edit its rules and rebuild there. It uses no optional world, scheduler,
inspector, action or replay library.

Use Linux x86-64, Git, curl, tar, sha256sum, a C toolchain, Python 3.12,
Node 22 or newer with npm, Rust via rustup, and Chromium with SwiftShader.
See [Linux setup](../../../docs/VALIDATION.md#reproduce-the-manual-suite)
for Blood and Chromium dependencies. No SDL, native wgpu or external models
are required. Run these commands in a clean checkout. They download pinned
build inputs. Choose a fresh project directory each time.

```sh
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
rustup target add wasm32-unknown-unknown
python3 -m venv .tools/relay-venv
source .tools/relay-venv/bin/activate
python3 -m pip install Pillow==13.0.0 playwright==1.62.0
export CHROMIUM=/usr/bin/chromium
export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
project=$(mktemp -d)/relay
scripts/conformance/relay/install.sh "$project"
cd "$project"
cat target/relay/abi.json
python3 -m http.server 8080 --bind 127.0.0.1 --directory target/relay/web
```

Open [the local app](http://127.0.0.1:8080/) in a WebGPU-enabled browser.
Start with Space, enable sound and jump with J at the red strip. Space also
pauses. The automated test already used headless Chromium, checked cue
starts, compared screenshots and verified cleanup. Stop the server with
Ctrl+C before rebuilding.

## Change the application

* Edit `app/mission.blood` to change the route rules, jump or body setup.
  The application stores its own state in five words. The solver owns
  physics resources. The navigation instance is independent of both.
* Edit `examples/relay/app.js` to change keyboard and touch bindings, the
  animation callback, fixed-step budget and audio cues. The robot is made
  locally by `fixture.py`.
* Run `./build.sh` and `python3 examples/relay/check_web.py` from the
  project. These commands use the local SDK. Keep the toolchain on PATH.
  If you change application behavior, update the corresponding test.

## What the checks cover

`audit.json` lists every package, grant, host source and archive digest.
The selected audio packages declare filesystem access for file loading.
Relay uses their browser output module. Its application WASM imports only
six solver functions. The builder checks their names and signatures via
direct WASM linking, rejects a deliberately incompatible binding and
requires Relay ABI 1.0. It matches the navigation module's import names
to the actual JS host. The route test exercises that host at runtime.
The JS boundary has no static parameter-type check.

`sdk/` contains sources and notices. Cargo builds outside that directory.
The web folder uses npm's locked Recast 0.44.0 dependencies with scripts
disabled. The generated directory is a local evaluation workspace. Keep
the notices and review all licenses before any redistribution. These tests
do not measure acoustic output, physical GPU speed or presentation latency.
