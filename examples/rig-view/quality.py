"""Compare full and simplified geometry. Treat simplification as lossy."""
import json
from pathlib import Path
import numpy as np

base = Path(__file__).resolve().parents[2] / "target/rig-view"
runs = [base / f"{name}-gpu-512" for name in ("knight", "knight-low")]


def summarize(run):
    records = {1: [], 10: [], 50: []}
    for line in (run / "stages.log").read_text().splitlines():
        if line.startswith("stages "):
            _, n, initial, upload, *times = line.split()
            records[int(n)].append([float(t) for t in times])
            assert int(upload) == 176 + int(n)*41*48
    result = {"residentUploadBytes": int(initial)}
    for n, rows in records.items():
        assert len(rows) == 20 and all(len(row) == 5 for row in rows)
        result[n] = {"frameUploadBytes": 176+n*41*48,
                     "p95ms": np.sort(rows, axis=0)[18].round(4).tolist()}
    return result


differences = {}
for count in (1, 10, 50):
    for pose in range(4):
        name = f"rig-{count}-{pose}.rgba"
        images = [np.fromfile(run / name, dtype=np.uint8).reshape(540,960,4).astype(np.int16)
                  for run in runs]
        delta = np.abs(images[0][:,:,:3] - images[1][:,:,:3])
        differences[name] = {"meanAbsoluteRGB": round(float(delta.mean()), 4),
                             "pixelsOver16": int((delta.max(axis=2) > 16).sum()),
                             "peak": int(delta.max())}
print(json.dumps({"stages": ["Blood", "upload", "skin", "light", "camera"],
                  "full": summarize(runs[0]), "reduced": summarize(runs[1]),
                  "differences": differences}, indent=2))
