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
