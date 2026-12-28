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
