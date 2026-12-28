# bs_clock

Use `advance(period, carry, elapsed, limit)` for a fixed whole-unit period.
For an integer rate like 60 Hz with millisecond input, call
`advance_hz(60, 1000, carry, elapsed_ms, limit)` once per host frame.
Start carry at zero and pass `batch.remainder.to_u32()` to the next call.
Keep units and rate consistent across calls. The rate helper stores a
fraction of a tick with denominator `units_per_second`.

The application chooses the catch-up limit, runs `batch.ticks` updates
and decides how to report `batch.dropped` whole ticks. Only the fractional
remainder carries forward. A zero limit drops all due whole ticks.
Zero rate or denominator and out-of-range carry return `.None`.
The implementation uses 64-bit integer intermediates for 32-bit inputs.

The [conveyor example](../../examples/custom-world/conveyor) uses 60 Hz
and caps each host frame at four updates.

## Coalesce periodic work

Use `periodic(first, interval)` for work that can skip overdue updates,
such as the [lamp audit reader](../../examples/custom-world/lamp).
A zero interval returns `.None`. The application calls
`take_due(mut schedule, now)` at its chosen point in the update order.
It returns the latest due tick and the number of earlier intervals skipped,
or `.None` before the next deadline. Deadlines remain anchored to `first`.
With first tick 3 and interval 4, a first poll at tick 12 yields tick 11,
two skipped deadlines and a next deadline of 15. Polling again at 12 adds
no work. A schedule ends when its next deadline would exceed u64.
