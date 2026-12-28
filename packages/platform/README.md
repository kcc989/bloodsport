# Platform

[Build an independent reader and connect a live host](EXTERNAL.md).

Add `Dep { name: "platform" }` for portable data types, clocks, scheduling and
service results. Select a host backend in the application. The package owns
no windows, global event loop or simulation state.

## Run independent windows

Use one `Clock` per monotonic time domain. `advance` accepts ties and rejects
backwards samples. Allocate a `frame_slot(hz)` per presentation schedule
(1 to 1000 Hz). On each iteration call `schedule` for every slot with the
same timestamp. Pass the previous result's `wait_ns` as the next budget,
starting with the maximum time your application can wait. Handle `.None`
as an invalid rate or clock sample. Inactive slots keep the budget unchanged.
On resume the deadline starts from a new epoch. The application decides
how to use elapsed periods, when to simulate and when to present.

Route [input](../input/README.md) by source, including focus and close.
Track delivery delay with `observe_delay` and frame intervals with
`observe_frame` in separate caller-owned histograms. Pass inactive frames
through the frame clock to exclude suspended intervals. See the
[runner](../../examples/platform-runner/README.md) for independent loops.

## Request services explicitly

Check `support` for host features and handle each operation's result.
A browser feature can be available while permission is denied. The
[service matrix](../../examples/platform-only/SERVICES.md) covers individual
effects and teardown. Grant local reads only for an application-selected
root or file. Keep clipboard, export and replacement permissions separate.
Follow the [recording export example](../../examples/platform-runner/EXPORT.md)
for create-only saves and one-shot replacement of inspected recordings,
including filesystem assumptions and cleanup errors.

Run `examples/platform-only/proof.sh test` from the repository root for
isolated Blood tests. See the [host probe](../../examples/platform-only/README.md)
for native and browser prerequisites and live tests.
