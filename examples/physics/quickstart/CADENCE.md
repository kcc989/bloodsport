# Fixed ticks under uneven rendering

A stalled frame can delay the first visible response without changing the
simulation. Build the [tuning lab](TUNING.md#run-the-comparison) with
`--web --tune` to run the comparison. To repeat it with a [saved pair](PRESETS.md),
substitute your JSON path below. Omit `--web` for Linux alone.

```sh
CHROMIUM=/usr/bin/chromium python3 target/physics-workshop/cadence.py \
  --web --pair target/physics-workshop/pair.json
```

[The caller](cadence.py) supplies three commands at 17, 507 and 2009 ms.
They start movement, apply the pulse and request braking. These off-grid
times intentionally differ from the interactive preset preview. [The Blood
loop](tune.blood.in) takes each command at the first tick starting at or
after its timestamp. For each frame it runs all ticks ending by that frame,
including zero or multiple ticks. Integer timestamps use 72,000 units/s.
A command arriving between two ticks never affects an earlier tick.

For the bundled current preset at **60 simulation ticks/s**, all five
schedules ended at capsule X = 5.3665 m. The table shows milliseconds
from each command to the first frame showing its response.

| Render schedule | Moving | Sphere spinning | Slowing | Support after pulse |
| --- | ---: | ---: | ---: | ---: |
| 30 Hz | 49.67 | 26.33 | 24.33 | 726.33 |
| 60 Hz | 33.00 | 26.33 | 24.33 | 709.67 |
| 144 Hz | 38.56 | 27.72 | 25.72 | 715.22 |
| Repeating 7, 23, 11, 9, 50 ms | 33.00 | 34.00 | 32.00 | 723.00 |
| 60 Hz with two 100 ms gaps | 33.00 | 76.33 | 74.33 | 709.67 |

The 507 ms pulse first affects the tick ending at 533.33 ms. A 60 Hz
frame aligns with that boundary. A 144 Hz frame next arrives at 534.72 ms.
Slowing means achieved X speed fell below the sample just before braking.
A slope can delay that crossing. Support means a walkable probe sample.

The Linux driver checks all 12 simulation values per tick for both presets.
Headless Chromium runs the same schedule in WASM and draws the latest
completed pose to canvas without interpolation. The driver checks the
chosen ticks and traces. Frame times are synthetic. The comparison excludes
input polling, CPU time, compositor delays and physical display latency.
