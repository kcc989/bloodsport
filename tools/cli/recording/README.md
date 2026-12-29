# Focused digital action recorder

## Start a meter app

From a trusted checkout with Blood 0.0.25 and Python 3.11+ on PATH,
use the minimal starter. The plain starter stays unchanged without
`--recorder`. Read the `recorder` field in either inventory command.
Only `packages` contains compiler-derived Blood symbols.

```sh
cli="$PWD/tools/cli/bloodsport"
"$cli" describe
"$cli" api --guide --package bs_clock --symbol bs_clock.advance
lab=$(mktemp -d)
tools/cli/bloodsport kit "$lab/sdk.tar.gz" --with-hosts --with-extras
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
python3 controls.py --host native --save take.json --evidence frames > baseline.json
python3 controls.py --replay take.json --verify frames > replay.json
cmp baseline.json replay.json
```

### Compare a live take with a replay

Stay in the generated app directory. The `Map` in `controls.py` translates
Space and Up to `charge` and `boost`. The Blood function `advance` owns the
rules. In `meter_host.py`, `Observer` records the resulting integer `level`
and the RGB digest at each completed tick. Both paths use this contract.

1. Keep the successful `baseline.json`, `take.json` and `frames/` above.
   For a display-free alternative, create the baseline from
   the sample in a fresh app after the sample commands above.

   ```sh
   cp sample.json take.json
   python3 controls.py --replay take.json --evidence frames > baseline.json
   ```

2. Rebuild and render the same tape offline. Save a new directory.
   This runs all 40 native steps, including any after the live stop.
   The replay labels `frames.json` with `source` set to `offline-native-rgb`.
   The compact timeline only identifies the native host. Retain the full
   frame receipt to distinguish a replay from an SDL session.
   `--verify` checks existing evidence. Keep each pin from the
   producing command separately from its frame directory.

   ```sh
   python3 controls.py --replay take.json --evidence rebuilt > rebuilt.json
   timeline_pin() { python3 -c 'import json,sys; print(json.load(sys.stdin)["timeline_sha256"])' < "$1"; }
   A=$(timeline_pin baseline.json)
   B=$(timeline_pin rebuilt.json)
   "$cli" inspect frames --timeline --receipt "$A" --select level --ticks 0:0 > first.json
   last=$(python3 -c 'import json; print(min(31,json.load(open("first.json"))["total"]-1))')
   "$cli" inspect frames --timeline --receipt "$A" --select level --ticks "0:$last" \
     --against rebuilt --against-receipt "$B" --compare-frames
   ```

3. Expect JSON `status: match` through `last`. The read-only CLI checks
   up to 32 observed steps per request. For a 40-step baseline repeat
   with `--ticks 32:39`. A second manual take can yield `incompatible`
   because event ticks differ. Use the original tape.

For a predictable difference, use the sample baseline. In
`app/main.blood` temporarily change `batch.ticks * 3` to `batch.ticks * 4`.
Run the following and then restore the multiplier to 3.

```sh
python3 controls.py --replay take.json --evidence changed > changed.json
"$cli" inspect frames --timeline --receipt "$A" --select level --ticks 0:31 \
  --against changed --against-receipt "$(timeline_pin changed.json)" --compare-frames
```

Expect `different` at tick 6. The first boosted step takes level 4 to
7 in the baseline and 8 in the edited build. RGB first differs at the
same tick. After restoring the file, run `python3 controls.py --replay
take.json --verify frames`. Manual timings vary and a take without
overlapping actions will never exercise the multiplier.

### What the meter verifies

Each focused session runs application code during recording. SDL uses a
native Blood library and Chromium runs Blood WebAssembly. Only completed
steps are applied. The preview leaves one tick for input delivery, catches
up at most eight steps per poll and completes at 40 ticks. A shorter take
must include at least two complete ticks. Late changes to displayed input,
loss of focus and overruns discard the take. Restart with Enter in a fresh
session. No window or input is needed for later verification.

The starter computes all 40 levels with the stdio driver and compares the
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

Install from a trusted SDK checkout with Blood 0.0.25. The recorder itself
needs Python 3.11+.
The recorder is an optional companion to an existing source kit. Install
it in its own directory. It uses the SDK registry for both platform
adapters and leaves the application workspace and SDK lock untouched.

```sh
lab=$(mktemp -d)
tools/cli/bloodsport kit "$lab/kit.tar.gz" --with-hosts
tools/cli/bloodsport kit "$lab/kit.tar.gz" --recorder "$lab/input"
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
(including NumPy, LLVM 19 and bgpu), create two independent
apps. Keep Blood, Clang and the exported WGPU_HOME available after moving.
The example installation includes only the CLI modules needed by the
adapters. Use the checkout for general CLI commands.

```sh
lab=$(mktemp -d)
tools/cli/bloodsport kit "$lab/sdk.tar.gz" --with-hosts --with-extras
tools/cli/bloodsport new "$lab/rail" --template rail --kit "$lab/sdk.tar.gz"
scripts/conformance/studio/install.sh "$lab/studio"
tools/cli/bloodsport kit "$lab/sdk.tar.gz" --recorder "$lab/input" \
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

## Observe public values during capture

The installed `recording.observations.Observer` accepts a named, versioned
contract. Your application decides which values to publish, which completed
steps to sample and how to obtain its own frame. Here is a two-field example
using the installed Python package.

```python
import hashlib
from recording.observations import Observer

log = Observer("yard.1", {"load":"integer", "open":"boolean"},
               rate=20, ticks=40, rgb=(136,32))

def after_step(tick, world, app_surface):
    log.sample(tick, {"load":world.load, "open":world.open},
               capture=app_surface.read_rgb)

# After a successful stop, bind the observations to the exact action bytes.
digest = hashlib.sha256(controls.encode(take.record())).hexdigest()
report = log.report(digest)
```

Use the existing app loop or pass `on_progress=callback` to
`recording.surfaces.drive`. The callback receives the completed step count
and current semantic tape while focused and recording. The application
chooses when to advance, how to handle delayed events and how to cap
catch-up work. Discard all measurements if cancelled or if replay disagrees.

- Start at tick zero. Emit one row per completed step, at most 256.
  `end_ns` is the first integer nanosecond at the end of the fixed step,
  rounded up from the rational tick clock. It measures simulation time.
- Declare 1–16 fields of type `integer`, `boolean` or `number`. Use finite
  numbers and integers within ±(2^53−1). Missing, extra and text values
  are rejected. Never include secrets in public names or data.
- Omit both `rgb` and `capture` for semantic-only recording. With both
  enabled, return exactly width × height × 3 bytes of row-major app RGB8,
  up to 4 MiB per callback. The observer stores only the SHA-256. It has
  no display access. Your callback must read only your app buffer.
- During fresh replay, feed a new observer the same number of completed
  steps and call `rebuilt.verify(report, digest)`. A mismatch identifies
  the first differing field, clock or RGB tick. Save a new baseline if
  the public contract changes. A receipt cannot authenticate its author.

The Night Rail panel adds `--observe` to live runs.
The meter preserves its existing frame files and adapts this public record
to its original receipt format.

## Inspect a saved observation window

Keep `timeline_sha256` from the capture's JSON output separately from the
artifact. From the meter app directory, with `cli` set to the checkout's
absolute `tools/cli/bloodsport` path, run:

```sh
pin=$(python3 -c 'import json; print(json.load(open("baseline.json"))["timeline_sha256"])')
"$cli" inspect frames --timeline --receipt "$pin" --select level --ticks 0:1
```

Select 1–32 observed ticks, inclusive. The reader needs only
`timeline.json` and `observations.json`. It verifies the trusted pin and
returns the recorded source and compiler-version hashes. It performs no
rebuild. The source set covers the meter application, view, host files,
clock sources and recorder installation receipt. Rail uses the isolated
project sources and its Blood view. Neither digest identifies the entire
machine or graphics driver. For read-only MCP registration see
`tools/cli/MCP.md` in the checkout.

To publish another app's verified report, pass its exact source-set
SHA-256 and Blood version string to `recording.timelines.encode(report,
host, source_sha256, compiler)`. Use `native` or `browser` as the host.
Write the two returned byte strings under their fixed names in a fresh
directory. Retain the SHA-256 of the returned `timeline.json` bytes as
the trusted pin. Publish only after validating replay.

For a read-only comparison, add `--against OTHER_DIR --against-receipt
OTHER_PIN` to the timeline inspection command. Select the same approved
fields on both sides. Add `--compare-frames` to compare RGB digests.
The CLI checks tape identity and contract compatibility first. See
`tools/cli/MCP.md` for window limits, statuses and per-alias permissions.
