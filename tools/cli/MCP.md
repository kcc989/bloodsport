# Inspect selected recordings over MCP

The optional server uses local standard input and output. It has no HTTP endpoint.
Use Python 3.12 with the tested packages in a dedicated environment:

```sh
python3 -m venv .tools/inspection
.tools/inspection/bin/python -m pip install mcp==1.29.0 Pillow==13.0.0
tools/cli/bloodsport run --example dispatch --record queue.json
.tools/inspection/bin/python tools/cli/test_mcp.py
```

Configure your MCP client's stdio launcher with absolute paths. Replace
`/checkout` with the repository location. The example assumes you recorded
`queue.json` there.

```json
{
  "command": "/checkout/.tools/inspection/bin/python",
  "args": [
    "-B", "/checkout/tools/cli/mcp_server.py",
    "--trace", "jobs=/checkout/queue.json",
    "--stream", "jobs=queue.pending",
    "--capture", "triangle=/checkout/tools/cli/evidence/draw",
    "--preview", "triangle"
  ]
}
```

Without arguments the server exposes only the local CLI registry and empty
recording lists. Use a trusted checkout and trusted recordings. Select only
streams and pictures appropriate for the connected client. The client receives
their contents and may pass them on to a model. The server cannot redact
private data embedded in a selected observation value or visible in a picture.

* Repeat `--trace name=file` for individual v1/v2 traces up to 64 MiB each.
  Only tick counts and comparison results are available by default.
  Enable individual observation values with `--stream name=stream`.
* Repeat `--capture name=directory` to verify and inspect frame metadata.
  Enable thumbnail output per capture with `--preview name`. Previews
  are reconstructed from decoded pixels, limited to 256 pixels per side.
* Use 1–64 letters, digits, underscores or hyphens for an alias.
  All registrations are loaded at startup. Restart to refresh.

| Tool | Example arguments | Result |
| --- | --- | --- |
| capabilities | `{}` | CLI discovery and session aliases |
| observations | `{"trace":"jobs","stream":"queue.pending","start":0,"count":4}` | Rows by offset, at most 100 and 64 KiB per page |
| replay_difference | `{"baseline":"jobs","candidate":"jobs"}` | First recorded input hash, state hash or length difference |
| frame | `{"capture":"triangle","index":0}` | Verified RGBA digest, dimensions, duration in ns and unique count |
| thumbnail | `{"capture":"triangle","index":0}` | PNG when explicitly enabled |

MCP does not launch applications, load programs named in traces, accept
filesystem paths in calls, or return raw inputs, snapshots or program output.
Its only subprocess is the fixed CLI `describe` command at startup.
Recorded hash agreement cannot prove a replay was executed. To run an actual
simulation use the [CLI replay command](README.md) with a trusted program.
The client test launches a fresh server, initializes the session, lists tools,
checks all five calls and tests registration boundaries against a Blood trace.

## Open a recorded play session

After [recording a terrain sequence](players/README.md#record-physics-and-rendered-frames-together),
add the following arguments at startup. Each `--session` registers the same
alias for trace comparison and verified frame retrieval.

```sh
python3 tools/cli/mcp_server.py \
  --session ball=target/flight-native --session browser=target/flight-web \
  --stream ball=pose.y --preview browser
```

Call `capabilities` first. Inspect `sessions.ball.failed_ticks` and
`sessions.ball.unique`. Use `replay_difference` with baseline `ball` and
candidate `browser` for exact hash comparison. For values, call
`observations` with trace `ball` and stream `pose.y`. For the corresponding
browser frame, use `frame` or `thumbnail` with capture `browser` and the
same action index. Session frames expose decoded digest, size, unique count
and whether any recorded check failed at that action. They exclude timings.

The server loads fixed local `trace.json`, `checks.json` and 1–64 numbered
PNGs. Each must match the recorded file digest. Register completed, trusted
sessions only. The manifest is supplied by the operator and cannot attest
to the origin of the recording. Stream values and thumbnails remain opt-in.
The server exposes no input commands, output paths or live tuning controls.

### Inspect a cross-host diagnosis

From the SDK checkout, choose the two saved traces and grant access only
to the required stream. Replace `DIR` with a [diagnosis](DIAGNOSE.md)
output folder.

```sh
python3 tools/cli/mcp_server.py --trace web=DIR/baseline.json \
  --trace linux=DIR/candidate.json --stream web=radius --stream linux=radius
```

Call `observations` for each alias with `stream="radius"`, `start=2`,
`count=1` to read the third per-input sample. Use the CLI report for
tolerance-aware verdicts. The MCP hash comparison sees all observation
hashes and has no tolerance policy. No project or input execution is exposed.

## Share a public object

After the [independent app exercise](object_example/README.md), add these
arguments to the local server. Use an absolute path to a completed recording.

```text
--session lab=/path/to/native
--stream lab=shape.radius
--stream lab=shape.scale
--object lab=shape
```

The server adds the read-only `public_snapshot` tool only when an object
is selected. Every member stream must also be selected at startup.
`capabilities` lists enabled names under `sessions.lab.objects`.
Call `public_snapshot` with `{"session":"lab","name":"shape","tick":1}`
to retrieve the projected fields, tick, schema digest, checkpoint hashes
and decoded frame digest. A PNG preview needs separate permission.
No raw replay snapshot, tuning operation or live channel is exposed.

## Compare an object's components

For the [selection exercise](object_example/README.md#compare-components-and-track-replacement),
register a completed session and its object with these arguments.

```text
--session lab=/path/to/selection-native
--object lab=selection
--stream lab=selection.id
--stream lab=cursor.x
--stream lab=shape.scale
--stream lab=shape.radius
```

Call the read-only `object_diff` tool with

```json
{"session":"lab","name":"selection","before":0,"after":1,
 "generation":1,"component":"appearance","properties":["shape.radius"]}
```

The result includes only the selected changes and checkpoint and frame
identifiers. Without the optional generation guard, comparing 0 and 3
reports replacement. Use `frame` with the same session alias and endpoint
tick to inspect a verified capture. Thumbnail permission is separate.
Property selection narrows one response. The operator must still approve
all streams of the registered object. For narrower access register a
separate object with fewer fields in the application.

## Read a pinned live timeline

The [meter starter](recording/README.md#start-a-meter-app) writes a timeline
with `--evidence DIR`. [Night Rail](rail/PANEL.md#check-what-rendered-during-the-take)
writes one with `--observe`. Keep the capture command's JSON stdout separately.
Take `timeline_sha256` from that trusted result. Older takes without a pin
need a fresh capture. The example below uses the meter's `live.json` and
`frames/` with `tools` set to the checkout's absolute `tools/cli` path.

```sh
pin=$(python3 -c 'import json; print(json.load(open("live.json"))["timeline_sha256"])')
"$tools/bloodsport" inspect frames --timeline --receipt "$pin" --select level --ticks 0:1
python3 "$tools/mcp_server.py" --timeline meter=frames --receipt "meter=$pin" --stream meter=level
```

Use `capabilities.timelines` to discover only the selected fields. Call
`observations` with `{"trace":"meter","stream":"level","start":0,"count":2}`.
For Rail use the capture directory and its own pin and register
`--stream rail=train.block` with the `rail` alias. Repeat `--stream` or the
CLI's `--select` per public field. CLI tick endpoints are inclusive. The
server returns at most 32 rows per call, stopping at the observed end.
It accepts up to 16 timeline registrations and freezes them at startup.

Only `timeline.json` and `observations.json` are needed. The reader checks
the supplied receipt digest, the report digest, field types and step clock
before projecting values. Results include host, simulation time and hashes
of the recorded source set and Blood version string. No raw actions, frame
data, frame hashes, snapshots, application paths or sibling values reach
the client. Timeline aliases have no thumbnail or execution capability.

These pins detect drift against the operator's trusted capture. They cannot
authenticate a replacement supplied alongside its own pin. Inspection does
not read current sources or replay code. For changed projects run the
app's separate replay command and compare its result. On a receipt error
restore the original files or recapture, then restart the server.

## Compare two recorded windows

Use the two trusted pins returned by capture as `A` and `B`. Choose
1–32 steps that both takes observed. This example checks the first 16
meter steps. For Rail replace `level` with `train.block`.

```sh
"$tools/bloodsport" inspect before --timeline --receipt "$A" \
  --against after --against-receipt "$B" --select level --ticks 0:15 --compare-frames
```

The command reads the two timeline files per directory. It never runs
the applications. Omit `--compare-frames` for fields alone. With the flag,
the reader compares recorded RGB digests without returning images or
digests. Valid comparisons exit successfully. Check the JSON `status`:

| Status | What the result establishes |
| --- | --- |
| `match` | Exact equality for selected fields and any requested frame checks in this window |
| `different` | `first_tick` is the earliest selected change. `first_field` gives its own tick, name and values. `first_frame_tick` locates the first RGB change independently |
| `incompatible` | `reasons` identifies differences in schema ID or selected types, clock, action tape or requested frame size |
| `incomplete` | At least one capture ends before the requested window does. Choose a smaller interval |

For simultaneous field differences, selection order breaks ties. A
null frame tick with `frames: false` means no frame check was requested.
Separate live takes often have different tape digests, even with similar
controls. Use recordings from the same tape. Compare early windows first
to locate the first difference across a longer session. The report names
the two hosts, receipt pins, source sets and compiler-version hashes.
A difference alone cannot establish its cause.

For MCP, opt each alias into comparison at startup. A read grant alone
cannot authorize comparison. Enable frame equality separately on both
aliases if needed.

```sh
python3 "$tools/mcp_server.py" \
  --timeline a=before --receipt "a=$A" --stream a=level --compare a --compare-frames a \
  --timeline b=after  --receipt "b=$B" --stream b=level --compare b --compare-frames b
```

Call `timeline_difference` with
`{"baseline":"a","candidate":"b","fields":["level"],"start":0,"count":16,"frames":true}`.
Only fields granted on both sides may be requested. The tool is available
when at least two aliases have comparison grants. Invalid pins, ungranted
fields and invalid window sizes fail the request.
