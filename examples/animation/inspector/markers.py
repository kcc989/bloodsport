"""Validate exported clip markers before passing them to a Blood application."""
import argparse
import json
from math import isfinite
from pathlib import Path


def fields(items):
    record = dict(items)
    if len(record) != len(items):
        raise ValueError("duplicate field")
    return record


def validate(text, duration):
    if not isfinite(duration) or duration < 0:
        raise ValueError("invalid clip duration")
    rows = json.loads(text, object_pairs_hook=fields)
    if type(rows) is not list or len(rows) > 64:
        raise ValueError("expected an array with at most 64 events")
    previous = 0
    for index, row in enumerate(rows):
        if type(row) is not dict or row.keys() != {"time", "id"}:
            raise ValueError(f"event {index} requires exactly time and id")
        time = row["time"]
        if type(time) not in (float, int) or not previous <= time <= duration:
            raise ValueError(f"event {index} outside sorted clip interval")
        if type(row["id"]) is not int or not 0 <= row["id"] <= 4294967295:
            raise ValueError(f"event {index} requires an unsigned 32-bit id")
        previous = time
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--duration", type=float, required=True)
    args = parser.parse_args()
    try:
        events = validate(args.path.read_text(encoding="utf8"), args.duration)
    except (ValueError, OSError, RecursionError) as error:
        parser.error(str(error))
    print(f"{len(events)} events in {args.duration:g} seconds")
