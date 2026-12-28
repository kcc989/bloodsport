"""Semantic event protocol shared by native and web play adapters."""
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter_ns


def fingerprint(text):
    raw = hashlib.sha256(text.encode()).digest()
    return dict(lo=int.from_bytes(raw[:8], "little"), hi=int.from_bytes(raw[8:16], "little"))


def publish(schema, index, previous, command, values, provenance):
    payload = json.dumps(values, sort_keys=True)
    previous = fingerprint(json.dumps(previous, sort_keys=True) + command)
    row = dict(snapshot=dict(schema=schema, payload=payload),
               checkpoint=dict(tick=index, input_hash=previous, state_hash=fingerprint(payload)),
               streams=[dict(stream=key, kind="event", tick=index, payload=json.dumps(value))
                        for key, value in values.items()])
    if index == 0 and provenance is not None:
        row["provenance"] = provenance
    print(json.dumps(row, allow_nan=False), flush=True)
    return previous


def emit(schema, request, step, provenance=None):
    destination = os.getenv("BLOODSPORT_PLAY_FRAMES")
    samples = []
    previous = fingerprint(schema)
    print(json.dumps(previous), flush=True)
    for index, command in enumerate(request["commands"]):
        start = perf_counter_ns()
        values, capture = step(json.loads(command))
        observed = perf_counter_ns()
        if destination and capture:
            capture(Path(destination) / f"{index:04d}.png")
        if destination:
            samples.append(dict(tick=index, action_ns=observed - start,
                                screenshot_ns=perf_counter_ns() - observed if capture else None))
        previous = publish(schema, index, previous, command, values, provenance)
    if destination and samples:
        slowest = max(samples, key=lambda sample: sample["action_ns"])
        profile = dict(format="bloodsport.play-profile.1",
                       scope="host action through observation", samples=samples,
                       slowest_tick=slowest["tick"])
        (Path(destination) / "profile.json").write_text(json.dumps(profile, indent=2) + "\n")
