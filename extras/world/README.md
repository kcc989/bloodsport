# bs_world

Choose `Slots` for stable handles into application arrays, or `Store<T>` for
one small copyable value per live handle. This optional package has no
dependencies, host capabilities, update loop or game rules.

Add `extras/world` and your package to the Blood workspace and include
`Dep { name: "bs_world" }` in the application's dependencies.

```blood
let scores = bs_world.store<u64>()
let first = bs_world.spawn(mut scores, 10u64)
assert bs_world.replace(mut scores, first, 20u64)
assert (bs_world.lookup(scores, first) ?? 0) == 20
assert bs_world.remove(mut scores, first)
let next = bs_world.spawn(mut scores, 5u64)
assert bs_world.lookup(scores, first) is .None
assert next.slot == first.slot && bs_world.size(scores) == 1
```

Keep each ID with its original store. Two stores may issue identical IDs.
Slot reuse changes the generation and exhausted generations retire. Lookup
returns a copy. Write changes back with `replace`, which returns false if
the ID has expired. Removal clears the value but keeps capacity for reuse.
For large records or multiple arrays, use `empty`, `allocate`, `alive` and
`release` directly and check liveness before indexing. The application
chooses which handles to process and in what order.

The [platformer](../../examples/platformer/main.blood) owns the command
loop, movement rules, input window and state hashes. Its respawn test sends
delayed input to a removed body and checks the new body stays grounded.

```sh
tools/cli/bloodsport api --package bs_world
tools/cli/bloodsport test
tools/cli/bloodsport run --example platformer --record target/player.json
tools/cli/bloodsport replay target/player.json
```

## Share handles across component types

Use a single `Slots` with any number of `Column<T>` values. Each column
belongs to that pool for its lifetime. Never reset or swap the pool without
also discarding its columns. IDs carry a slot and generation, no pool identity.

1. Use `allocate` to create a live ID. `attach` inserts or replaces a value.
   `detach` clears only that column. `release` invalidates the ID in all
   columns, including those the caller did not visit.
2. `members` snapshots IDs with one component. `join` snapshots IDs with
   both, including zero and false values. Both return ascending slot order.
   For a third condition read `component` on each returned ID. Recheck
   after structural edits because a snapshot can contain expired IDs.
3. For a stable update phase, collect `defer_release` and `defer_spawn`
   requests in a `pending()` queue. Call `commit` at your chosen boundary.
   All releases happen first in request order. Stale or repeated requests
   increment `rejected`. Allocation then uses the most recently freed slot
   first. Use each spawn ticket to index `created` and initialize components.
   `removed` contains the successfully retired IDs in release order.
   Save any final values you need before committing.

Each column stores copyable values and generation tags through its highest
attached slot. A released value remains allocated until overwritten but
cannot be read through the column. Queries scan up to that high-water mark
(the shorter column for a join) and allocate an ID vector for the results.
Use the lower-level pool with your own layout for sparse high-index data.

See the standalone [conveyor](../../examples/custom-world/conveyor) for
a two-column update, ordered delivery events, deferred replacement and
a caller-controlled clock.
