# Find the first changed observation across Blood builds

Use `diagnose` when two trusted native projects can consume the same JSON
commands and expose some of the same typed observations. Each project owns
its state, event order, schedule and checkpoint layout. Both builds run
locally. No browser, graphics driver, server or Python package is required.

## Try it with a queue migration

Start in a checkout with Blood 0.0.25 and its native toolchain on PATH
([setup](../../docs/SDK.md)). Use Python 3.10 or newer.

```sh
cli="$PWD/tools/cli/bloodsport"
work=$(mktemp -d)
python3 tools/cli/debug_queue.py "$work/Queue"
cd "$work/Queue"
```

The exercise creates independent workspaces from the observable starter and
keeps the original, a faulty port and the repair. The new snapshot format
renames the list of pending deadlines. A separate change accidentally reports
the current clock time for every released job. The pending counts still
agree. Even the faulty port and the repair save identical snapshots.

Open `failure/timeline.html` locally. At input 2 the clock advances from 3 to
7. The original emits deadlines `[6,4]` in submission order. The faulty port
emits `[7,7]`. The first difference has path `[0,0]`, the first observation
in that stream and its first array element. Both builds independently
restore their checkpoint after input 1 and reproduce the final two inputs.
Compare `count-only/report.json` and `success/report.json` to see how the
scope of a passing comparison depends on the streams selected.

## Run the public commands

```sh
"$cli" describe
"$cli" describe --project original
"$cli" schema inputs --project original
"$cli" schema observation --project regression
"$cli" diagnose original regression --inputs drive.json \
  --select queue.pending --select queue.released --output investigation
```

The last command exits 1 for this regression. Read the JSON summary on
stdout. An operational error also exits nonzero and reports a diagnostic on
stderr. Require a complete report before interpreting a difference.

```sh
"$cli" inspect investigation/candidate.json --timeline --ticks 1:3 --select queue.released
"$cli" inspect investigation/baseline.json --snapshot 1
"$cli" replay investigation/baseline.json --project original --isolated --from-tick 2
"$cli" replay investigation/candidate.json --project regression --isolated --from-tick 2
"$cli" diagnose original repaired --inputs investigation/inputs.json \
  --select queue.pending --select queue.released --select queue.interval --output verified
```

Expect exit 0 on the last command. The CLI verifies the full suffix within
each build, including state hashes, snapshots and all streams. A difference
at tick 0 requires a fresh run. On a match, it checks from the midpoint.
A failed restore or a changed suffix prevents publication of a verdict.

## Integrate another application

- Read `describe` → `diagnose` for protocol, backend and input limit.
  Both projects need a v2 registration, `trace_schema` and
  `isolated_sources`. Staging copies registered sources and the manifest.
  It provides build separation only. Run trusted applications.
- Provide a JSON array of 1–4096 inputs within both applications' limits.
  The same canonical commands go to both builds. Their rolling input hashes
  must agree. The applications parse and validate their own commands.
- Repeat `--select` for 1–32 distinct names. Check that each stream has
  the same meaning and units across versions. Selected declarations must
  agree. Other registrations and snapshot schemas may differ. An optional
  stream with no observations on either side cannot establish a match.
- Comparison is exact and type-sensitive, including nested values and
  repeated events in each stream. The order between different streams is
  ignored. Ties use selection order. An equal result covers only the
  selected behavior for these inputs. Use [sample and diff](PARITY.md)
  for backend reports with explicit floating-point tolerance.
- Use a fresh output directory. `report.json` identifies the Blood and
  configured C driver versions and executable SHA-256 hashes, native
  development mode, host OS and architecture, staged source hashes, binary
  hashes, input file digest, trace digests and verified checkpoint ranges.
  This does not inventory all shared libraries. The report references
  source builds. Keep your original workspaces to rebuild them.
- `observations.json` contains full selected values and per-stream changes.
  The script-free HTML abbreviates long values. The two replay traces
  contain full inputs, observations, opaque application state and any
  application-provided provenance. Review them before sharing. Diagnosis
  executes applications through the local CLI and adds no MCP mutation.
