# Headless example runner

From the repository root with Python 3.10+, Blood 0.0.25 and Clang 16+ on PATH
(or set BLOOD_CC), run:

```sh
make -C tools/cli test
tools/cli/bloodsport run --example custom-world --record grid.json
tools/cli/bloodsport inspect grid.json --stream grid.cell --ticks 1:3
tools/cli/bloodsport replay grid.json
tools/cli/bloodsport run --example platformer --record jump.json
tools/cli/bloodsport inspect jump.json --stream player.height --ticks 7:10
```

Record files must be new. Use `--inputs path.json` with `run` for a JSON array
of 1–100,000 integer commands, one per simulation tick. Defaults exercise
movement and a buffered jump. Both applications own initialization and stepping.

* **custom-world** uses a single wrapping 8×8 grid position. 0 waits, 1 moves
  right and 2 moves down. Synthetic 10/22 ms host frames feed a 16 ms fixed
  accumulator. The reported cell is y × 8 + x.
* **platformer** is a vertical jump simulation. 1 requests a jump and 0 waits.
  Each command drives one step. An application-owned body vector uses a
  generational ID and accepts jump requests for three ticks including the press.
  Its snapshot covers height, biased velocity and request start/duration.

The Python launcher builds a temporary Blood workspace containing only the selected
packages, invokes the native entry and captures its stdout. Add examples explicitly
to APPS. Entries accept the JSON input array on stdin and emit a bs_replay.Checkpoint
and a bs_inspector.Sample as successive JSON lines per zero-based tick. Only
application-selected scalar streams are visible. The v1 trace stores example,
inputs and ticks with cumulative input hashes, post-update state hashes and samples.
Preserve unsigned 64-bit JSON integers when editing. Replay starts at initialization
and compares all ticks against the current binary. Hashes are diagnostic and provide
no authentication. There is no snapshot restore, live control, GPU or video capture.

## Provenance and measurement

[Bloodshot frame_hash.blood](https://github.com/anomalyco/bloodshot/blob/9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96/src/host/capture/frame_hash.blood)
(MIT, Anomaly, see extras/replay/LICENSE.bloodshot) has source SHA-256
`e5f4dc1623d2db67a27d6e9ad86f36eb7508d07968579891bccf05c60ea04545`.
The host module's full closure needs GPU buffers, stage and theme state. The
replay package extracts only WY_S0–3, FrameHash, wymix and wy_step (exported
as fold), with JSON derives and a fixed SDK seed. It consumes app-defined
word pairs. It does not reproduce the GPU buffer serialization.

Linux x86-64 AMD EPYC 9V74, Blood 0.0.25 default build, Debian Clang 19.1.7:
one 10,000-tick run took 8.334 ms and replay took 12.126 ms for native child
startup, input, simulation, serialization and pipe IO. Excludes compilation
and Python trace parsing/comparison. This is a smoke measurement, not a budget.

```sh
python3 -c 'import json; print(json.dumps([1,2,0,1]*2500))' > commands.json
tools/cli/bloodsport run --example custom-world --inputs commands.json --record large.json
tools/cli/bloodsport replay large.json
```
