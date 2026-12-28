"""Shared, read-only operations on headless trace data."""
import adapters

LEGACY = "bloodsport.headless.v1"


def ticks(trace):
    rows = trace["ticks"]
    if (trace["format"] not in (LEGACY, adapters.FORMAT)
            or type(rows) is not list or not 1 <= len(rows) <= 100_000
            or type(trace["inputs"]) is not list or len(rows) != len(trace["inputs"])):
        raise ValueError("incomplete or unsupported trace")
    for i, row in enumerate(rows):
        if type(row["tick"]) is not int or row["tick"] != i:
            raise ValueError("unexpected tick order")
    return rows


def samples(trace, lo, hi, stream=None):
    if not 0 <= lo <= hi:
        raise ValueError("invalid tick interval")
    for row in ticks(trace)[lo:hi+1]:
        observations = [row["sample"]] if trace["format"] == LEGACY else row["streams"]
        for sample in observations:
            if type(sample["tick"]) is not int or sample["tick"] != row["tick"]:
                raise ValueError("observation tick mismatch")
            if stream is None or sample["stream"] == stream:
                yield sample


def condition(raw, schema):
    """Breakpoints use the same data-only predicate as a single play assertion."""
    import json
    import scenarios

    if raw is None:
        return None
    if not schema:
        raise ValueError("breakpoints require a registered trace schema")
    scenarios.validate_schema(schema)
    rule = json.loads(raw)
    if type(rule) is not dict or "tick" in rule:
        raise ValueError("expected a JSON assertion without tick")
    scenarios.validate_assertion(dict(rule, tick=0), {"inputs": [None]}, schema)
    return rule


def matches(trace, index, rule):
    import scenarios

    case = dict(inputs=trace["inputs"], expect=[dict(rule, tick=index)])
    return scenarios.evaluate(case, trace["trace_schema"], trace)[0]["pass"]


def timeline(trace, lo, hi, raw):
    import scenarios

    rows = ticks(trace)
    if trace["format"] != adapters.FORMAT or not 0 <= lo <= hi or lo >= len(rows):
        raise ValueError("expected a v2 trace and nonempty tick interval")
    schema = trace.get("trace_schema")
    rule = condition(raw, schema)
    if schema:
        scenarios.validate_schema(schema)
    for i in range(lo, min(hi + 1, len(rows))):
        row = rows[i]
        if schema:
            scenarios.validate_tick(schema, row)
        if any(type(s["tick"]) is not int or s["tick"] != i for s in row["streams"]):
            raise ValueError("observation tick mismatch")
        if rule is not None and not matches(trace, i, rule):
            continue
        entry = dict(tick=i, input=trace["inputs"][i], state_hash=row["state_hash"],
                     input_hash=row["input_hash"], streams=row["streams"])
        if rule is None:
            yield entry
        else:
            adapters.validate_snapshot(row["snapshot"])
            yield dict(entry, snapshot=row["snapshot"])
            return
    if rule is not None:
        raise ValueError("no matching breakpoint in requested interval")
