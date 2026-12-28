# Conveyor in an isolated workspace

From the checkout root with Blood 0.0.25 and its native toolchain on PATH,
run the example with a JSON list of host frame durations in milliseconds.

```sh
echo '[16,17,1,33,100]' | python3 examples/custom-world/conveyor/run.py
```

The runner creates a temporary workspace with the application and only
[bs_world](../../../extras/world) and [bs_clock](../../../extras/clock).
It runs Blood check, tests, the native build and deterministic scheduling
checks before passing stdin to the executable. Each stdout row reports
the cumulative simulation tick, dropped ticks for this frame and an
ordered list of delivered parcel serials.

The application owns a 60 Hz loop with at most four updates per frame.
Two parcels move at different speeds. A third has no stride component and
stays off the belt. Each update queries moving parcels, emits delivery
events in slot order and replaces completed parcels after the query.
New parcels start moving on the next tick. The 33 ms frame delivers parcels
1 and 4. The final 100 ms frame advances four ticks and drops two.
