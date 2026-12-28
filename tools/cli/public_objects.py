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
    layout(schema, objects)
    for action, preset in presets.items():
        if (not name_ok(action) or actions is not None and action not in actions
                or type(preset) is not dict or set(preset) not in ({"stream", "value"}, {"stream", "value", "object"})
                or preset["stream"] not in exposed):
            raise ValueError("presets must bind registered actions to public object fields")
        if preset["stream"] in schema.get("identities", {}).values():
            raise ValueError("identity fields cannot be tuned")
        if "object" in preset:
            target = preset["object"]
            identities = schema.get("identities", {})
            if (not name_ok(target) or target not in identities or preset["stream"] not in objects[target]):
                raise ValueError("expected a generation-bound public property")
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
    view = history(trace, label)
    if type(index) is not int or not 0 <= index < len(view["rows"]):
        raise ValueError("expected a recorded tick")
    result = dict(view["rows"][index])
    result.pop("frame_sha256")
    if result["generation"] is None:
        result.pop("generation")
    return result


def project(trace, label, index, names):
    schema = trace["trace_schema"]
    row = trace["ticks"][index]
    scenarios.validate_tick(schema, row)
    if (any(item["tick"] != index for item in row["streams"])
            or not all(adapters.valid_hash(row[k]) for k in ("input_hash", "state_hash"))):
        raise ValueError("invalid object tick or checkpoint")
    fields = {s["stream"]: s["value"] for s in row["streams"] if s["stream"] in names}
    if len(adapters.canonical(fields).encode()) > 8192:
        raise ValueError("public object exceeds 8 KiB")
    return dict(object=label, tick=index, fields=fields, input_hash=row["input_hash"], state_hash=row["state_hash"],
                schema_sha256=trace["object_schema_sha256"])


def layout(schema, objects):
    components = schema.get("components", {})
    identities = schema.get("identities", {})
    if any(type(m) is not dict or m.keys() - objects.keys() for m in (components, identities)):
        raise ValueError("components and identities require public objects")
    for name, key in identities.items():
        if key not in objects[name] or schema["streams"][key]["type"] != "integer":
            raise ValueError("expected a public integer generation stream")
    for name, groups in components.items():
        if type(groups) is not dict or not 1 <= len(groups) <= 16:
            raise ValueError("expected 1..16 named components")
        for group, keys in groups.items():
            if (not name_ok(group) or type(keys) is not list or not 1 <= len(keys) <= 16
                    or not all(map(name_ok, keys)) or len(set(keys)) != len(keys)
                    or not set(keys) <= set(objects[name]) or identities.get(name) in keys):
                raise ValueError("component must select public object properties")


def history(trace, name):
    """Materialize only the selected object, retaining no raw replay payloads."""
    schema = trace["trace_schema"]
    scenarios.validate_schema(schema)
    objects, _ = verify(trace)
    if not name_ok(name) or name not in objects or not 1 <= len(trace["ticks"]) <= 64:
        raise ValueError("expected one public object and 1..64 frames")
    key = schema.get("identities", {}).get(name)
    views = []
    previous = highest = 0
    for i, row in enumerate(recordings.ticks(trace)):
        item = project(trace, name, i, objects[name])
        generation = item["fields"].get(key)
        if key:
            if (not 0 <= generation < 2**53 or generation and generation != previous and generation <= highest):
                raise ValueError("stale or reused object generation")
            previous, highest = generation, max(highest, generation)
            if generation == 0:
                item["fields"] = {key: 0}
        item.update(generation=generation, frame_sha256=row.get("frame_sha256"))
        views.append(item)
    return dict(rows=views, names=objects[name], components=schema.get("components", {}).get(name, {}), identity=key)


def difference(view, before, after, component=None, properties=None, generation=None):
    rows = view["rows"]
    if type(before) is not int or type(after) is not int or not 0 <= before < after < len(rows):
        raise ValueError("expected two increasing recorded ticks")
    a, b = rows[before], rows[after]
    left, right = a["generation"], b["generation"]
    if generation is not None and (type(generation) is not int or generation <= 0 or left != generation
                                   or right != generation):
        raise ValueError("stale or absent object generation")
    allowed = set(view["names"]) - {view["identity"]}
    if component is not None:
        if not name_ok(component) or component not in view["components"]:
            raise ValueError("unknown public component")
        allowed = set(view["components"][component])
    if properties is None:
        properties = sorted(allowed)
    if (type(properties) is not list or not 1 <= len(properties) <= 16 or not all(map(name_ok, properties))
            or len(properties) != len(set(properties)) or not set(properties) <= allowed):
        raise ValueError("select 1..16 distinct public properties in this component")
    if left is None:
        status = "untracked"
    elif not left:
        status = "created" if right else "absent"
    elif not right:
        status = "deleted"
    else:
        status = "same" if left == right else "recreated"
    changes = {}
    if status in ("same", "untracked"):
        for key in properties:
            x, y = a["fields"][key], b["fields"][key]
            if adapters.canonical(x) != adapters.canonical(y):
                changes[key] = dict(before=x, after=y)

    def endpoint(row):
        if not re.fullmatch("[0-9a-f]{64}", row.get("frame_sha256") or ""):
            raise ValueError("missing frame receipt, record a fresh session")
        return {key: row[key] for key in ("tick", "generation", "input_hash", "state_hash", "frame_sha256")}

    return dict(object=a["object"], component=component, properties=properties, identity=status,
                before=endpoint(a), after=endpoint(b), changes=changes, schema_sha256=a["schema_sha256"])


def compare_frames(trace, directory, name, before, after, component=None, properties=None, generation=None):
    import film
    result = difference(history(trace, name), before, after, component, properties, generation)
    for endpoint in (result["before"], result["after"]):
        image = film.decode(directory / f"{endpoint['tick']:04d}.png", endpoint["frame_sha256"])
        endpoint["rgba_sha256"] = hashlib.sha256(image.tobytes()).hexdigest()
    return result
