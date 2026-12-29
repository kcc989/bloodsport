"""Optional stream contracts that an application declares."""
TYPES = {"integer": (int,), "number": (int, float), "boolean": (bool,),
         "string": (str,), "array": (list,), "object": (dict,), "null": (type(None),)}


def validate_schema(schema):
    if (type(schema) is not dict or not isinstance(schema.get("id"), str)
            or not schema["id"] or not schema.get("streams")):
        raise ValueError("expected a named trace schema with registered streams")
    if type(schema["streams"]) is not dict:
        raise ValueError("expected a stream map")
    for name, rule in schema["streams"].items():
        if (not name or type(rule) is not dict or rule.get("kind") not in ("counter", "event", "span")
                or type(rule.get("type")) is not str or rule["type"] not in TYPES
                or type(rule.get("per_tick", False)) is not bool
                or rule["kind"] == "counter" and rule["type"] != "integer"
                or rule["kind"] == "span" and rule["type"] != "object"):
            raise ValueError(f"invalid registration for stream {name}")


def validate_tick(schema, tick):
    seen = set()
    for row in tick["streams"]:
        name = row["stream"]
        rule = schema["streams"].get(name)
        if (not rule or row["kind"] != rule["kind"] or type(row["value"]) not in TYPES[rule["type"]]
                or rule.get("per_tick") and name in seen):
            raise ValueError(f"invalid stream {name} at tick {tick['tick']}")
        seen.add(name)
    for name, rule in schema["streams"].items():
        if rule.get("per_tick") and name not in seen:
            raise ValueError(f"missing stream {name} at tick {tick['tick']}")
