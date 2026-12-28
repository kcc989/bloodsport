# bs_action

This optional package has no host or input dependencies. Choose its pieces
independently. The [lamp example](../../examples/custom-world/lamp) uses
the existing [input mapper](../../packages/input/bindings.blood) to combine
a key and chord before emitting application events.

## Interpret action samples

Call `phase(previous, current)` with the mapped action's held flag before
and after each event. The result is `.Idle`, `.Pressed`, `.Held` or
`.Released`. Sampling once after a frame can miss a press and release in
that frame. Preserve input order when edges matter.

The application decides which transitions are permitted. Pass a copyable,
equality-comparable state to `transition(mut state, expected, target)`.
It returns true only when the current value matches the expected source
and the target differs. This is a local value update with no concurrency
or callback machinery. For buffered actions use `Window` with `active` and
`consume`. A window starting at 4 with duration 2 is active at 4 and 5.

## Share events between readers

Create `journal<MyEvent>(capacity)` with a positive capacity and a copyable
payload. A journal grows on demand to its capacity. Each successful
`publish` adds one event with a zero-based sequence number. New events
overwrite the oldest retained entry when full. Publication returns false
at sequence exhaustion and leaves the last event intact.

Each reader keeps the cursor returned by `subscribe(log, .Future)` or
`subscribe(log, .Retained)`. Future starts after existing events. Retained
starts at the oldest available entry. Do not reuse cursors with a different
journal. To unsubscribe, discard the cursor.

`poll(log, mut reader)` returns `.None` when caught up. Otherwise the
delivery contains `sequence`, `value` and `missed`, the number overwritten
before this delivery for this reader. One reader cannot drain another's
history. A slow consumer can use the loss count to request fresh state.
Choose a lossless queue instead when the producer must stop on overflow.

```sh
tools/cli/bloodsport api --package bs_action
tools/cli/bloodsport test
echo '[1,0,1,0,1,1,2,0]' | python3 examples/custom-world/lamp/run.py
```

## Build a utility-based decision

The optional [decision helpers](decision.blood) use only values supplied by
the application. The [routing example](../../examples/custom-world/routing)
selects a station from a batch of capacity observations.

1. Put a stable source key, application tick and typed payload in
   `Observation<T>`. Call `fresh(sample, now, max_age)` to reject future
   samples and observations older than the inclusive age limit. Keep the
   timestamps in the same clock domain.
2. Apply your own eligibility rules and compute one signed integer
   `Score` per available choice. Use unique, stable keys. `choose` scans
   the supplied slice without allocating. It returns the highest utility
   and prefers the smallest key on ties, even when all scores are negative.
   An empty slice produces `.None`. The caller decides whether to impose
   a minimum acceptable score.
3. For an application with discrete modes, pass the current state, one
   event and a slice of `Rule<State, Event>` to `react`. It checks the
   rules in order and applies the first matching source and event. A
   self-loop consumes that match. The return value reports whether state
   changed. No match leaves state unchanged.

For a clock-driven consumer, poll `bs_clock.take_due` when evaluation is
appropriate. Use the returned tick for the schedule and your observation
time for freshness. If other systems need transitions, publish the selected
key and tick to an application-owned journal after changing state. For
event-driven evaluation a caller can simply run the decision when input
arrives. No clock or journal dependency is required.

```sh
tools/cli/bloodsport api --package bs_action --symbol bs_action.choose
tools/cli/bloodsport api --package bs_action --symbol bs_action.react
```
