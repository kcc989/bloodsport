# Compare two motion presets

[Compare render schedules](CADENCE.md) to separate fixed simulation timing
from the first frame showing a response.

Use [the tuning lab](TUNING.md#run-the-comparison) to decide which
measurements to change before testing controls with players. Chromium
renders both runs. Linux replays the same Blood simulation and can export
a numerical trace.

![Comparison at 1.15 s showing 0.678 m of horizontal separation and both recovery times](evidence/pair.png)

## Record a comparison

1. Choose a simulation rate and settings, then click **Pin current as reference**.
   The grey outline and outer spin mark follow this run. The rate applies to both.
2. Change one setting. **Seek to impulse** pauses at the end of the first tick
   affected by the 0.5 s pulse. **Seek to landing** pauses at the first
   walkable sample after liftoff for the current run. **Swap runs** reverses
   the comparison. ΔX is current capsule X minus reference X.
3. **Save pair** downloads both configurations to a local JSON file.
   **Load pair** restores the controls and recomputes the trajectories.
   To try an existing comparison, select [pair.json](pair.json) from the checkout.

For Linux, build once with `examples/physics/quickstart/run.sh --tune`.
The combined browser build also produces these files. From the repo root,
run the following with the example pair or substitute your downloaded file.

```sh
python3 target/physics-workshop/tune.py --pair target/physics-workshop/pair.json \
  --csv target/physics-workshop/trajectories.csv
```

The CSV contains one row per completed tick, starting at 1/rate seconds.
Each side includes capsule X/Y, achieved X velocity, support, sphere X,
X velocity, Z spin, quaternion Z/W, mass, inertia and the capsule rest flag.
The version 1 JSON holds a shared rate and two sets of menu values.
It stores only input settings. Keep the app revision with your measurements
because future changes to the loop or solver can change the result.

## Evaluate weight and recovery

- **Weight.** Keep the impulse fixed and vary sphere mass. Compare translation
  immediately after the pulse. Restore mass, then vary inertia and compare spin.
  The capsule uses its own virtual mass and receives an extra vertical impulse.
- **Control.** Compare time to regain 2.75 m/s against time to regain support.
  Either can happen first. Shorter speed recovery may increase overshoot.
  Check braking travel after the 2 s stop request before choosing an air response.
- **Timing.** Repeat at the intended simulation rate. One tick at 30 Hz is
  33.3 ms. A one-sample change in landing time can come from sampling or
  ground snap. Landing here means walkable support, not an impact force.

At 60 Hz the bundled pair changes four controls together to illustrate the
display. Speed recovery takes 0.850 s in the reference and 0.383 s in the
current run. Horizontal separation peaks at 0.855 m and ends at 0.498 m.
Isolate one variable before attributing either difference to a setting.
Evaluate input latency, camera response and player preference separately.
