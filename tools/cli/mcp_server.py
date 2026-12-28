"""Explicitly selected, read-only recording views on local MCP stdio."""
import argparse
import io
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP, Image
from mcp.types import ToolAnnotations

sys.dont_write_bytecode = True
import adapters
import frames
import film
import recordings
import public_objects
from recording import timelines

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                       idempotentHint=True, openWorldHint=False)


def selected(entries):
    result = {}
    for entry in entries:
        key, sep, value = entry.partition("=")
        if not sep or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key) or not value or key in result:
            raise ValueError("expected a unique alias=path")
        result[key] = Path(value)
    return result


def fingerprint(value):
    if not adapters.valid_hash(value):
        raise ValueError("invalid recorded hash")
    return f"{value['hi']:016x}{value['lo']:016x}"


def trace_view(path, allowed, objects=()):
    if not path.is_file() or path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("trace must be a regular file up to 64 MiB")
    data = json.loads(path.read_bytes())
    keys = [(fingerprint(t["input_hash"]), fingerprint(t["state_hash"]))
            for t in recordings.ticks(data)]
    streams = {name: [] for name in allowed}
    for row in recordings.samples(data, 0, len(keys)-1):
        if row["stream"] in streams:
            # Project only the named stream. Never export sibling fields or snapshots.
            item = dict(tick=row["tick"], kind=row.get("kind", "counter"), value=row["value"])
            if item["kind"] not in ("counter", "span", "event"):
                raise ValueError("invalid observation kind")
            streams[row["stream"]].append(item)
    if not all(streams.values()):
        raise ValueError("requested stream was not recorded")
    views = {}
    if objects:
        if not 1 <= len(keys) <= 64:
            raise ValueError("expected a bounded interactive recording")
        labels, _ = public_objects.registration(data["trace_schema"])
        for label in objects:
            if label not in labels or not set(labels[label]) <= allowed:
                raise ValueError("object needs explicit stream permissions for all fields")
            views[label] = public_objects.history(data, label)
    return keys, streams, views


def capture_view(directory, pictures):
    from PIL import Image as Pixels

    if (directory / "manifest.json").is_symlink():
        raise ValueError("capture manifest must be local")
    data = frames.load(directory)
    size = tuple(data["size"])
    seen = {}
    rows = []
    for row in data["frames"]:
        sha = row["rgba_sha256"]
        ns = row["draw_through_readback_ns"]
        if type(ns) is not int or ns < 1:
            raise ValueError("invalid capture time")
        if sha not in seen:
            if (directory / f"{sha}.png").is_symlink():
                raise ValueError("linked frames are unsupported")
            raw = frames.decode(directory, sha, size)
            seen[sha] = None
            if pictures:
                image = Pixels.frombytes("RGBA", size, raw)
                image.thumbnail((256, 256))
                buffer = io.BytesIO()
                image.save(buffer, format="PNG")
                seen[sha] = buffer.getvalue()
        rows.append(dict(rgba_sha256=sha, duration_ns=ns))
    return dict(size=size, unique=len(seen), frames=rows), seen


def session_view(directory, pictures, allowed, objects=()):
    # Only fixed names. Never resolve links, filenames or paths supplied by a manifest.
    trace = directory / "trace.json"
    checks = directory / "checks.json"
    if (directory.is_symlink() or trace.is_symlink() or checks.is_symlink()
            or not checks.is_file() or checks.stat().st_size > 16 * 1024**2):
        raise ValueError("expected local session files")
    data = trace_view(trace, allowed, objects)
    count = len(data[0])
    manifest = json.loads(checks.read_bytes())
    digests = manifest["screenshots_sha256"]
    if (count > 64 or type(digests) is not dict
            or set(digests) != {f"{i:04d}.png" for i in range(count)}):
        raise ValueError("expected 1..64 recorded screenshots")
    failures = set()
    for row in manifest["assertions"]:
        if (type(row["pass"]) is not bool or type(row["tick"]) is not int
                or not 0 <= row["tick"] < count):
            raise ValueError("invalid check summary")
        if not row["pass"]:
            failures.add(row["tick"])
    seen, rows = {}, []
    for i in range(count):
        name = f"{i:04d}.png"
        for obj in data[2].values():
            recorded = obj["rows"][i]["frame_sha256"]
            if recorded is not None and recorded != digests[name]:
                raise ValueError("object frame receipt differs from manifest")
        image = film.decode(directory / name, digests[name])
        sha = hashlib.sha256(image.tobytes()).hexdigest()
        rows.append(dict(rgba_sha256=sha, size=image.size, failed=i in failures))
        if sha not in seen:
            seen[sha] = None
            if pictures:
                image.thumbnail((256, 256))
                buffer = io.BytesIO()
                image.save(buffer, format="PNG")
                seen[sha] = buffer.getvalue()
    return data, (dict(unique=len(seen), frames=rows, failed_ticks=sorted(failures)), seen)


def view(items, alias):
    if alias not in items:
        raise ValueError("unknown registration")
    return items[alias]


def server(args):
    # The only subprocess is fixed at startup. No client arguments reach the CLI.
    cli = Path(__file__).with_name("commands.py")
    registry = json.loads(subprocess.check_output([sys.executable, "-B", cli, "describe"]))
    files = selected(args.trace)
    folders = selected(args.capture)
    sessions = selected(args.session)
    logs = selected(args.timeline)
    pins = selected(args.receipt)
    if (logs.keys()!=pins.keys() or len(logs)>16 or
            logs.keys() & (files.keys() | folders.keys() | sessions.keys())):
        raise ValueError("register up to 16 unique timeline aliases and matching receipt pins")
    if sessions.keys() & (files.keys() | folders.keys()):
        raise ValueError("session aliases must be unique")
    allowed = {name: set() for name in files.keys() | sessions.keys() | logs.keys()}
    objects = {name: set() for name in sessions}
    for entry in args.object:
        alias, sep, label = entry.partition("=")
        if not sep or not public_objects.name_ok(label):
            raise ValueError("expected session=object")
        view(objects, alias).add(label)
    for spec in args.stream:
        name, sep, stream = spec.partition("=")
        if not sep or not stream:
            raise ValueError("expected trace=stream")
        view(allowed, name).add(stream)
    if not set(args.preview) <= folders.keys() | sessions.keys():
        raise ValueError("unknown preview alias")
    comparisons, frame_checks = set(args.compare),set(args.compare_frames)
    if not frame_checks <= comparisons <= logs.keys():
        raise ValueError("register timeline aliases for comparison before enabling frame checks")
    windows, pairs = {}, {}
    for key,path in logs.items():
        selection = timelines.select(path,str(pins[key]),allowed[key],frames=key in frame_checks)
        windows[key] = selection.public
        if key in comparisons:
            pairs[key] = selection
    traces = {name: trace_view(path, allowed[name]) for name, path in files.items()}
    captures = {name: capture_view(path, name in args.preview) for name, path in folders.items()}
    for name, folder in sessions.items():
        traces[name], captures[name] = session_view(folder, name in args.preview, allowed[name], objects[name])
    mcp = FastMCP("bloodsport-recordings", log_level="WARNING")

    @mcp.tool(annotations=READ)
    def capabilities() -> dict[str, Any]:
        """List SDK CLI registrations and the recording aliases exposed in this session."""
        return dict(cli=registry,
                    timelines={k:dict(ticks=v["total"],fields=v["fields"],rate_hz=v["rate_hz"],
                                      compare=k in pairs,compare_frames=k in frame_checks)
                               for k,v in windows.items()},
                    sessions={k: dict(failed_ticks=captures[k][0]["failed_ticks"],
                                      unique=captures[k][0]["unique"], objects=sorted(objects[k])) for k in sessions},
                    traces={k: dict(ticks=len(v[0]), streams=sorted(v[1])) for k, v in traces.items()},
                    captures={k: dict(frames=len(v[0]["frames"]), previews=k in args.preview)
                              for k, v in captures.items()})

    @mcp.tool(annotations=READ)
    def observations(trace: str, stream: str, start: int = 0, count: int = 20) -> dict[str, Any]:
        """Read registered fields by offset. Up to 32 timeline rows or 100 trace samples."""
        if trace in windows:
            if not stream:
                raise ValueError("missing field")
            return timelines.window(windows[trace],start,count,stream)
        if start < 0 or not 1 <= count <= 100:
            raise ValueError("invalid page")
        rows = view(view(traces, trace)[1], stream)
        page = rows[start:start+count]
        if len(adapters.canonical(page)) > 65536:
            raise ValueError("page too large")
        return dict(total=len(rows), rows=page)

    if len(pairs)>=2:
        @mcp.tool(annotations=READ)
        def timeline_difference(baseline: str, candidate: str, fields: list[str], start: int,
                                count: int, frames: bool=False) -> dict[str, Any]:
            """Compare 1..32 approved recorded steps. Frame checks require explicit operator permission."""
            return timelines.compare(view(pairs,baseline),view(pairs,candidate),fields,start,count,frames)

    @mcp.tool(annotations=READ)
    def replay_difference(baseline: str, candidate: str) -> dict[str, Any]:
        """Compare recorded input and state hashes. No simulation or executable is launched."""
        a = view(traces, baseline)[0]
        b = view(traces, candidate)[0]
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return dict(match=False, tick=i, field="input" if x[0] != y[0] else "state")
        if len(a) != len(b):
            return dict(match=False, tick=min(len(a), len(b)), field="length")
        return dict(match=True, ticks=len(a))

    @mcp.tool(annotations=READ)
    def frame(capture: str, index: int) -> dict[str, Any]:
        """Inspect one verified decoded frame and the capture's unique-frame count."""
        data = view(captures, capture)[0]
        if not 0 <= index < len(data["frames"]):
            raise ValueError("frame out of range")
        row = data["frames"][index]
        return dict({"size": data.get("size"), "unique": data["unique"]}, **row)

    @mcp.tool(annotations=READ, structured_output=False)
    def thumbnail(capture: str, index: int) -> Image:
        """Return a metadata-free thumbnail when the operator enabled previews."""
        row = frame(capture, index)
        png = captures[capture][1][row["rgba_sha256"]]
        if not png:
            raise ValueError("previews disabled")
        return Image(data=png, format="png")

    if any(objects.values()):
        @mcp.tool(annotations=READ)
        def public_snapshot(session: str, name: str, tick: int) -> dict[str, Any]:
            """Project registered per-tick scalar fields and checkpoint hashes, without raw snapshots."""
            rows = view(view(traces, session)[2], name)["rows"]
            if not 0 <= tick < len(rows):
                raise ValueError("tick out of range")
            return dict(rows[tick], rgba_sha256=captures[session][0]["frames"][tick]["rgba_sha256"])

        @mcp.tool(annotations=READ)
        def object_diff(session: str, name: str, before: int, after: int, component: str | None = None,
                        properties: list[str] | None = None, generation: int | None = None) -> dict[str, Any]:
            """Compare a registered object at two verified frames in one session."""
            obj = view(view(traces, session)[2], name)
            result = public_objects.difference(obj, before, after, component, properties, generation)
            for endpoint in (result["before"], result["after"]):
                endpoint["rgba_sha256"] = captures[session][0]["frames"][endpoint["tick"]]["rgba_sha256"]
            return result

    return mcp


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("trace", "capture", "stream", "preview", "session", "object", "timeline", "receipt", "compare", "compare-frames"):
        parser.add_argument("--" + flag, action="append", default=[])
    server(parser.parse_args()).run(transport="stdio")
