# Small application-owned loops

The [grid](main.blood) converts alternating 10 and 22 millisecond host
frames into 16 millisecond simulation ticks. It keeps its own position,
commands and replay checkpoints. From the checkout root, choose a fresh
recording path and run

```sh
mkdir -p target
tools/cli/bloodsport run --example custom-world --record target/grid.json
tools/cli/bloodsport inspect target/grid.json --stream grid.cell
tools/cli/bloodsport replay target/grid.json
```

The independent programs below stage only their selected packages in
temporary Blood workspaces. Their runners check, test and build before
processing stdin. Each prints JSON lines.

| Example | Application boundary | Packages |
|---|---|---|
| [Conveyor](conveyor) | Accumulate 60 Hz updates, query active parcels, then commit replacements | bs_clock, bs_world |
| [Lamp](lamp) | Map each input, publish actual changes and sample a second reader every four events | input, bs_action, bs_clock |
| [Routing](routing) | Evaluate observations on request and update one state machine | bs_action |

Choose the clock policy independently of event delivery. For example,
a late `take_due` poll can coalesce missed **deadlines** while a journal
reader still drains every retained **event**. Check `skipped` on the
deadline and `missed` on the delivery separately. A missed delivery means
the reader fell behind retention capacity and may need fresh state.
