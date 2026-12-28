"""Optional application-declared stream contracts and reproducible input cases."""
import adapters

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


def select(config, name):
    case = config.get("scenarios", {}).get(name)
    if not case or not isinstance(case["expect"], list) or not case["expect"]:
        raise ValueError("expected a registered scenario with assertions")
    if not isinstance(case["inputs"], list) or not 1 <= len(case["inputs"]) <= 100000:
        raise ValueError("invalid scenario commands")
    return case


def validate_assertion(row, case, contract):
    if (not isinstance(row, dict) or set(row) not in ({"tick", "stream", "values"}, {"tick", "stream", "within"})
            or type(row["tick"]) is not int or not 0 <= row["tick"] < len(case["inputs"])
            or row["stream"] not in contract["streams"]):
        raise ValueError("invalid scenario assertion")
    if "within" in row:
        bounds = row["within"]
        if (not isinstance(bounds, list) or len(bounds) != 2
                or not all(type(x) in (int, float) for x in bounds)
                or bounds[0] > bounds[1]):
            raise ValueError("invalid assertion range")
    elif not isinstance(row["values"], list):
        raise ValueError("expected ordered assertion values")
    adapters.canonical(row)


def evaluate(case, contract, trace):
    checks = []
    for row in case["expect"]:
        validate_assertion(row, case, contract)
        i, stream = row["tick"], row["stream"]
        actual = [obs["value"] for obs in trace["ticks"][i]["streams"] if obs["stream"] == stream]
        rule = "within" if "within" in row else "values"
        expected = row[rule]
        if rule == "within":
            ok = (len(actual) == 1 and type(actual[0]) in (int, float)
                  and expected[0] <= actual[0] <= expected[1])
        else:
            ok = adapters.canonical(actual) == adapters.canonical(expected)
        checks.append({"tick":i, "stream":stream, "rule":rule,
                       "expected":expected, "actual":actual, "pass":ok})
    return checks


def validate_count(config, commands):
    limit = config.get("max_inputs", 100000)
    if type(commands) is not list or not 1 <= len(commands) <= limit:
        raise ValueError(f"expected 1..{limit} inputs")
