# Motion workshop

Pause at 2.65 s and toggle the barrier. The capsule either waits at the
orange box or travels through the open lane. At 3 s the barrier leaves
and the capsule starts turning. The arm keeps swinging in both runs.

![Linux SDL rendering of a turn with the lane clear](evidence/native-turn.png)

## Launch

Use the [quickstart toolchain](README.md#run-it) and install pygame-ce in
your Python environment. Run these commands from the repository root.

```sh
python3 -m pip install pygame-ce==2.5.6
examples/physics/quickstart/run.sh --lab
python3 target/physics-workshop/lab.py
```

For both hosts, install the quickstart's Chromium dependencies and use
the following build instead. Open <http://127.0.0.1:7314/> in Chromium.

```sh
CHROMIUM=/usr/bin/chromium examples/physics/quickstart/run.sh --web --lab
python3 -m http.server 7314 --bind 127.0.0.1 --directory target/physics-workshop/web
```

Click a track or use **−** and **+** to change braking and turn rate.
Click the timeline to pause and seek. With focus outside the controls,
**Space** toggles playback, **← →** step one tick, **B** toggles the
barrier and **R** returns to the first frame.

## Read the motion

Each change runs [the Blood loop](demo.blood.in) from tick zero in a
fresh world. Playback samples those 240 results at a nominal 60 Hz.
Seeking doesn't advance physics. The turquoise line shows completed travel
and dots show the rest of that replay. The white marker shows facing.
The orange dots trace recent arm tip positions. The host projects the
solver's rotated local anchors into the front view.

Try these two configurations. Stop distance measures travel during the
braking interval from 1 to 1.5 s. Peak speed covers all four seconds.

| Brake (m/s²) | Turn (°/s) | Barrier | Stop (m) | Peak (m/s) | Final X, Z (m) |
| ---: | ---: | --- | ---: | ---: | ---: |
| 12 | 90 | on | 0.350 | 3.000 | 6.679, 1.886 |
| 6 | 180 | off | 0.725 | 3.437 | 9.031, 2.284 |

The forward target is 3 m/s. During a fast turn, lateral velocity takes
time to decay. At frame 217 in the second run the achieved velocity is
about (0.977, 3.000) m/s, giving 3.15 m/s horizontally. To tune this
independently, pass separate forward and lateral responses to
`character.axis_velocity`. The straight-line [quickstart](README.md#tune-the-stop)
isolates braking with turning disabled.

## Reproduce the comparison

The combined build renders the [native host](lab.py) on an offscreen
SDL surface and drives the [web controls](lab.mjs) in headless Chromium.
It leaves four PNGs under `target/physics-workshop`. [render.py](render.py)
checks the displayed frame, stopping distance, peak speed, barrier response,
turn and link lengths. It compares every trace value within 0.0001 absolute
error. The maximum difference was 2.99 × 10⁻⁸ or less over 6,240 values
on the tested Linux and Chromium builds. This measures simulation results.
Display latency, physical input devices and pixel equality are outside the check.

The app export `workshop_lab` takes braking in m/s², a 0 or 1 stream flag,
turn rate in radians/s and a 3,120-float output slice. Each tick writes
X, achieved X velocity, residual X displacement, upper angle in radians,
walkable flag, Z, achieved Z velocity, facing X/Z, elbow X/Y and tip X/Y.
The application owns the schedule, units and trace layout.
