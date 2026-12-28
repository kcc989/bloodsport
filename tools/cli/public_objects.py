"""Data-only projections of registered scalar observations. No world introspection."""
import hashlib
import re

import adapters
import recordings
import scenarios


def name_ok(name):
    return type(name) is str and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.-]{0,63}", name)


def registration(schema, actions=None):
    objects, presets = schema.get("objects", {}), schema.get("presets", {})
    if type(objects) is not dict or len(objects) > 16 or type(presets) is not dict or len(presets) > 32:
        raise ValueError("expected up to 16 objects and 32 presets")
    exposed = set()
    for label, fields in objects.items():
        if (not name_ok(label) or type(fields) is not list or not 1 <= len(fields) <= 16
                or not all(map(name_ok, fields)) or len(set(fields)) != len(fields)):
            raise ValueError("expected a named object with 1..16 distinct stream names")
        for field in fields:
            spec = schema["streams"].get(field)
            if not spec or not spec.get("per_tick") or spec["type"] not in ("integer", "number", "boolean", "string"):
                raise ValueError("objects require per-tick scalar streams")
            exposed.add(field)
    for action, preset in presets.items():
        if (not name_ok(action) or actions is not None and action not in actions
                or type(preset) is not dict or set(preset) != {"stream", "value"}
                or preset["stream"] not in exposed):
            raise ValueError("presets must bind registered actions to public object fields")
        kind = schema["streams"][preset["stream"]]["type"]
        if (kind not in ("number", "integer") or type(preset["value"]) not in scenarios.TYPES[kind]
                or not abs(preset["value"]) <= 2**53-1):
            raise ValueError("invalid numeric preset")
    return objects, presets


def digest(schema):
    return hashlib.sha256(adapters.canonical(schema).encode()).hexdigest()


def verify(trace):
    schema = trace["trace_schema"]
    if trace.get("object_schema_sha256") != digest(schema):
        raise ValueError("changed or missing object schema receipt")
    return registration(schema)


def snapshot(trace, label, index):
    schema = trace["trace_schema"]
    scenarios.validate_schema(schema)
    objects, _ = verify(trace)
    rows = recordings.ticks(trace)
    if (type(index) is not int or not 0 <= index < len(rows) or not name_ok(label) or label not in objects):
        raise ValueError("expected a registered object and a recorded tick")
    row = rows[index]
    scenarios.validate_tick(schema, row)
    if (any(item["tick"] != index for item in row["streams"])
            or not all(adapters.valid_hash(row[k]) for k in ("input_hash", "state_hash"))):
        raise ValueError("invalid object tick or checkpoint")
    fields = {s["stream"]: s["value"] for s in row["streams"] if s["stream"] in objects[label]}
    if len(adapters.canonical(fields).encode()) > 8192:
        raise ValueError("public object exceeds 8 KiB")
    return dict(object=label, tick=index, fields=fields, input_hash=row["input_hash"], state_hash=row["state_hash"],
                schema_sha256=trace["object_schema_sha256"])
