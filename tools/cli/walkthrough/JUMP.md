# Diagnose and repair a jump

Use an editable [physics project](PHYSICS.md) outside the checkout. The
Blood application owns the floor, body, jump rule and triangle projection.
This exercise changes one launch speed and checks the result against a
Chromium reference. It uses the same public commands for the initial
comparison, failed trial and repair.

## Run the exercise

Use a trusted Linux x86-64 checkout. Follow the [physics prerequisites](PHYSICS.md)
for Blood, LLVM 19 and Rust 1.95.0 with wasm32-unknown-unknown. Also install
the Vulkan loader and a working Vulkan driver, Chromium, Python Playwright,
Pillow and unzip. Set `CHROMIUM` for a browser outside `/usr/bin/chromium`.
From the checkout, install the pinned wgpu-native host if needed, or set
`WGPU_HOME` to an existing installation of v29.0.1.1.

```sh
scripts/wgpu.sh
export PATH="$PWD/.tools/blood:/usr/lib/llvm-19/bin:$PATH"
cli="$PWD/tools/cli/bloodsport"
lab="$(mktemp -d)/jump"
python3 tools/cli/walkthrough/jump.py "$lab"
cd "$lab"
cat summary.json
```

The runner packs the host sources with `scripts/sdk.py --with-hosts`, runs
`bloodsport new reference --template physics --kit hosts.tar.gz` and copies
the installation to `working/`. It keeps both editable projects. Diagnosis
uses the checkout CLI, a temporary loopback server, a controlled Chromium
canvas and offscreen Linux readback. Each comparison rebuilds both isolated
projects, including locked solver builds. Allow several minutes. The first
Cargo build may need network access.

## Read the evidence

Start with `summary.json`. A successful run prints the same JSON object
on stdout and exits 0. Require format `bloodsport.jump-workflow.1` and
`status` equal to `passed`. An expected difference is one of the checks.
For an interrupted run, check `step` and its corresponding log before
retrying in a new directory. Keep logs and command paths local.

| Comparison | Native source | Expected selected observations |
| --- | --- | --- |
| control | Original, launch speed 6.8 | Match Chromium before editing |
| failure | Speed 4.0, preserved in `broken.blood` | First difference in `y` at command 5 |
| repair | Restored speed 6.8 | Match Chromium again |

The input log drives five batches of eight solver steps to settle the
body, presses Space and advances four steps, then runs five more batches.
The trace index is zero-based. Command 5 ends at solver tick 44.
A larger canvas `y` means the body appears lower. Compare the exact solver
tick count and allow 0.005 canvas pixels for floating-point projection.
Each host rebuilds its own prefix, restores in memory and verifies the
six-command suffix. The harness compares input digests across all three runs.

```sh
"$cli" inspect failure/baseline.json --stream y --ticks 5:5
"$cli" inspect failure/candidate.json --stream y --ticks 5:5
diff -u working/app/scene.blood broken.blood
```

Open `failure/timeline.html` locally. Compare `browser.png`, `native.png`
and `diff.png` in each result directory. Diagnosis captures the first
difference or the midpoint on agreement. Both land on command 5 here.
`match` covers selected observations only. `pixel_exact` and
`changed_pixels` report separate, unmasked comparisons. The runner checks
that the browser image stays fixed and the repaired native image returns
to its native control. See each `report.json` for build and driver details
and `manifest.json` for file digests.

## Replay the edit by hand

From the same lab directory, keep the reference unchanged. Use a new
output directory for each invocation. The first diagnosis should exit 1
and print `match: false`. Check that it actually recorded the expected
difference before continuing. A build error can also exit 1.

```sh
cp -R working experiment
cp broken.blood experiment/app/scene.blood
"$cli" diagnose reference experiment --inputs failure/inputs.json \
  --select tick --select y --tolerance y=0.005 --pixels --output retry
```

Edit `experiment/app/scene.blood` in the call to `physics.Solver.velocity`.
Restore the vertical speed to 6.8, then replay the recorded commands.

```sh
"$cli" diagnose reference experiment --inputs retry/inputs.json \
  --select tick --select y --tolerance y=0.005 --pixels --output recheck
```

For your own registered project, choose meaningful streams from
`bloodsport.json` under `diagnosis.streams`. Adapt the input log to the
application. Start with exact comparison and justify any tolerance.
See [host diagnosis](../DIAGNOSE.md#compare-a-browser-host-with-linux)
for supported adapters and checkpoint limits.

## Example local run

One Linux x86-64 run used kit revision `4d250c58`, Blood 0.0.25,
Chromium 156 with SwiftShader and wgpu-native 29.0.1.1 with llvmpipe.
Both renderers used software. These are elapsed command times including
compilation and host startup with cached Cargo downloads. Concurrent work
varied during the run. Use `commands[].seconds` for your machine.

| Step | Seconds | First observed difference | Changed pixels |
| --- | ---: | --- | ---: |
| Pack and install | 0.67 | — | — |
| Control | 103.69 | None | 87 |
| Changed speed | 72.55 | Command 5, y 156.800 vs 168.299 | 780 |
| Inspect both values | 0.15 | — | — |
| Repair | 70.82 | None | 87 |

The complete exercise took 247.89 seconds. The maximum channel difference
between hosts was one level in the control and repair. The failure reached
241 levels. These values describe this run and are not acceptance thresholds.
