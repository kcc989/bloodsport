# Focused digital action recorder

## Start a meter app

From a trusted checkout with Blood 0.0.25 and Python 3.11+ on PATH,
use the minimal starter. The plain starter stays unchanged without
`--recorder`. Read the `recorder` field in either inventory command.
Only `packages` contains compiler-derived Blood symbols.

```sh
cli=tools/cli/bloodsport
"$cli" describe
"$cli" api --guide --package bs_clock --symbol bs_clock.advance
lab=$(mktemp -d)
python3 scripts/sdk.py "$lab/sdk.tar.gz" --with-hosts --with-extras
"$cli" --diagnostics "$lab/create.json" new "$lab/meter" --kit "$lab/sdk.tar.gz" --recorder
cd "$lab/meter"
blood test
python3 controls.py --status
python3 controls.py --sample --save sample.json > expected.json
python3 controls.py --replay sample.json > actual.json
cmp expected.json actual.json
```

The project can move away from the checkout. The sample reaches level 20.
Change the two action bindings in `controls.py` or the effect of boost in
`app/main.blood`. The Blood app updates the level every 50 ms. Boost triples the charge
only while Space is held. The optional preview draws the meter, two
action lamps and a progress strip in `view.blood`. The command line
driver in `app/driver.blood` uses the same `advance` function. The app
needs no display for sample or replay.

On Linux X11 with Clang C23 and SDL2 development headers, try the native
window. For Chromium use `--host browser` with Playwright and system
Chromium. Focus the window, press Enter, hold Space to charge and hold
Up simultaneously to boost. Release both, then press Enter to save.

```sh
python3 controls.py --host native --save take.json --evidence frames > live.json
python3 controls.py --replay take.json --verify frames > replay.json
cmp live.json replay.json
```

### What the meter verifies

Each focused session runs application code during recording. SDL uses a
native Blood library and Chromium runs Blood WebAssembly. Only completed
steps are applied. The preview leaves one tick for input delivery, catches
up at most eight steps per poll and completes at 40 ticks. A shorter take
must include at least two complete ticks. Late changes to displayed input,
loss of focus and overruns discard the take. Restart with Enter in a fresh
session. No window or input is needed for later verification.

The CLI computes all 40 levels with the stdio driver and compares the
observed prefix against a freshly built native view. Only the prefix
rendered before Stop can have live evidence. Omit `--evidence` to keep
frame data in memory only. With that option, `frames/frames.json` lists
the host, action digest and each observed level and RGB digest. The
numbered PPM files contain the corresponding 136×32 app pixels read from
the SDL rendering surface or canvas. They exclude the desktop and window
chrome. Multiple steps can be drawn during a single poll, so the files
do not measure display cadence. For independent replay use the same app
and `--verify`. A changed frame reports `diverged` and the first mismatched
tick. Restore the original files or record a new baseline. Receipts are
local drift checks and can be edited.

The status check reads prerequisite hints without opening a window or
authorizing input. `unverified` means the preliminary checks passed.
Display access, focus and library availability are tested during capture.
An error returns nonzero with JSON `error` and `recovery`. A missing host
package during creation leaves no project. Review `create.json` recovery
arguments to repack and retry. To check a moved installation, run
`python3 recorder/tools/cli/recording/verify.py`.

Test this workflow from the checkout using Xvfb, xwininfo, libX11 and libXtst.

```sh
METER_WINDOWS=1 python3 tools/cli/recording/test_starter.py
```

## Add to an existing project

Install from a trusted SDK checkout with Python 3.11+ and Blood 0.0.25.
The recorder is an optional companion to an existing source kit. Install
it in its own directory. It uses the SDK registry for both platform
adapters and leaves the application workspace and SDK lock untouched.

```sh
lab=$(mktemp -d)
python3 scripts/sdk.py "$lab/kit.tar.gz" --with-hosts
python3 tools/cli/recording/install.py "$lab/kit.tar.gz" "$lab/input"
python3 "$lab/input/tools/cli/recording/verify.py"
```

The directory can move independently of the checkout. Keep app sources
and output elsewhere. Verification detects local drift, including missing
SDK files. Use trusted tools and receipts. This check does not authenticate
downloaded code. To recover, install to a new directory.

## Register controls in your own host

Add the installed `tools/cli` directory to your Python path. The action
codec needs only the standard library. Importing it never opens a window.
Pass **only your focused app's** SDK events to one recorder per take.

```python
from recording.actions import Map, Recorder

controls = Map("crane.1", {"lift": "ArrowUp", "drop": "Space"}, rate=30, ticks=90)
take = Recorder(controls)
for batch in app_batches:
    for kind, code, timestamp_ns in batch:
        take.event(kind, code, timestamp_ns)
    verify_focus()  # raise on loss or uncertainty, including the stop batch
    if take.stop is not None:
        payload = controls.encode(take.record())
        break
```

Enter starts and stops. Escape, blur during a take, close or invalid
input cancel. Discard on any error and never save an unfinished take.
Use `controls.validate(controls.decode(payload))` for replay. The app
chooses what to do with the resulting tick, action and held fields.
Only arrows and Space may be mapped. Names and schema are public.
No physical bindings, text, absolute timestamps or desktop pixels are
serialized. Bump the schema when action meaning changes.

Use 1–240 Hz, 1–4096 ticks and at most 64 transitions, one per action
per tick. Tape reads are capped at 16 KiB. The optional `recording.surfaces`
module supplies focused SDL and Chromium hosts. Examples use Linux X11,
Clang C23, SDL2 headers, Python Playwright, Pillow and system Chromium.
Other window systems are unverified.

## Run both optional examples

From the checkout, with the Afterglow studio prerequisites installed
(including NumPy, LLVM 19, Rust and wgpu-native), create two independent
apps. Keep Blood, Clang and the exported WGPU_HOME available after moving.
The example installation includes only the CLI modules needed by the
adapters. Use the checkout for general CLI commands.

```sh
lab=$(mktemp -d)
python3 scripts/sdk.py "$lab/sdk.tar.gz" --with-hosts --with-extras
tools/cli/bloodsport new "$lab/rail" --template rail --kit "$lab/sdk.tar.gz"
scripts/conformance/studio/install.sh "$lab/studio"
python3 tools/cli/recording/install.py "$lab/sdk.tar.gz" "$lab/input" \
  --example rail --example afterglow
cd "$lab"
tools=input/tools/cli
python3 "$tools/recording/verify.py"
python3 "$tools/rail/console.py" rail trip --host native
python3 "$tools/rail/console.py" rail again --replay trip
python3 "$tools/afterglow/live.py" studio jump --host browser
python3 "$tools/afterglow/live.py" studio repeat --replay jump
```

Focus the canvas or window. Press Enter, then use Up to clear the signal,
Down to brake and Space to mark in Rail. In Afterglow use Space to jump
and Right to mark. Press Enter again to save. Each replay checks native
and Chromium simulation data. Frame checks use app buffers only.

To drive both apps on both hosts automatically, add Xvfb, xwininfo,
libX11 and libXtst and run these from the same lab directory.

```sh
python3 "$tools/rail/check_panel.py" rail proof
python3 "$tools/afterglow/test_live_tape.py" studio
python3 "$tools/recording/verify.py"
```
