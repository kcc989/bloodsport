"""Exercise crowd log rejection and fallback reporting with a completed run."""
from pathlib import Path
import sys

from crowd_report import report

lines = Path(sys.argv[1]).read_text().splitlines()
summary = report(lines, False)


def reject(rows, hardware=False):
    try:
        report(rows, hardware)
    except ValueError:
        return
    raise AssertionError("Unexpectedly accepted invalid profile")


reject(lines[:-1])
reject(lines[:5] + lines[4:])
reject(["Adapter SwiftShader", "Type integrated", *lines[2:]], True)
reject(["Adapter unknown", "Type unknown", *lines[2:]], True)
reject(["Adapter software", "Type cpu", *lines[2:]], True)
if summary["recognizedSoftware"]:
    reject(lines, True)

for state in ("unsupported", "disabled"):
    fallback = [*lines[:2], "timestamp_ns_per_tick 0", "queries " + state]
    fallback.extend(" ".join(line.split()[:11]) for line in lines[4:])
    result = report(fallback, False)
    assert result["timestampQuery"] == state and result["nsPerTick"] is None
    for run in result["results"]:
        assert run["ms"]["completion"]
        assert all(run["ms"][stage] is None for stage in ("skin", "shadow", "camera"))
    reject([*fallback[:2], "timestamp_ns_per_tick 1", *fallback[3:]])
print("Verified crowd report fallback and rejection cases")
