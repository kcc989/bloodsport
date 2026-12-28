"""Check completeness and internally consistent counters in Signal Field reports."""
import argparse
import json
import math
from pathlib import Path
import re


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(value):
    require(re.fullmatch("[0-9a-f]{64}", value), "invalid SHA-256")
    return value


def verify(native, paired, sustained):
    frames = native["rgba"]
    first = digest(frames["first"])
    require(first != digest(frames["moved"]) == frames["rebuilt"] == frames["again"],
            "native frames differ after rebuild or failed to move")
    require(native["cycles"] >= 200, "insufficient native cycles")
    previous = -1
    samples = native["samples"]
    cycles = sorted({1, native["cycles"], *range(10, native["cycles"], 10)})
    require([s["cycle"] for s in samples] == cycles, "missing native samples")
    for sample in samples:
        require(previous < sample["seconds"] < math.inf and sample["rss_bytes"] > 0,
                "invalid native measurement")
        previous = sample["seconds"]
    require(paired["native_first_rgba"] == first, "different native reference")
    require(digest(paired["canvas"]) == sustained["canvas"], "different browser images")
    for report, minimum in [(paired, 90), (sustained, 1800)]:
        samples = report["samples"]
        require(samples and samples[-1]["elapsed"] >= report["seconds"] >= minimum,
                "truncated browser run")
        previous = -1
        for index, sample in enumerate(samples):
            count = sample["submissions"]
            expected = 30*index + 1
            if index == len(samples)-1:
                require(index > 0 and expected-30 < count <= expected, "bad final generation")
            else:
                require(count == expected, "missing browser samples")
            require(previous < sample["elapsed"] < math.inf and sample["heap"] > 0,
                    "invalid browser measurement")
            require(sample["live"] == 0 and sample["buffers"] == count*2
                    and sample["textures"] == count and sample["status"] == "Released · 0 resources",
                    "unexpected browser resource counters")
            previous = sample["elapsed"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs=3, type=Path, help="native, paired, sustained JSON in order")
    verify(*(json.loads(path.read_text()) for path in parser.parse_args().reports))
    print("Native and browser lifetime reports agree")
