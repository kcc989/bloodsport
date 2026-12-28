"""Semantic event protocol shared by native and web play adapters."""
import hashlib
import json
import os
from pathlib import Path


def fingerprint(text):
    raw = hashlib.sha256(text.encode()).digest()
    return dict(lo=int.from_bytes(raw[:8], "little"), hi=int.from_bytes(raw[8:16], "little"))


def emit(schema, request, step):
    destination = os.getenv("BLOODSPORT_PLAY_FRAMES")
    previous = fingerprint(schema)
    print(json.dumps(previous), flush=True)
    for index, command in enumerate(request["commands"]):
        values, capture = step(json.loads(command))
        if destination and capture:
            capture(Path(destination) / f"{index:04d}.png")
        payload = json.dumps(values, sort_keys=True)
        previous = fingerprint(json.dumps(previous, sort_keys=True) + command)
        row = dict(snapshot=dict(schema=schema, payload=payload),
                   checkpoint=dict(tick=index, input_hash=previous, state_hash=fingerprint(payload)),
                   streams=[dict(stream=key, kind="event", tick=index, payload=json.dumps(value))
                            for key, value in values.items()])
        print(json.dumps(row), flush=True)
