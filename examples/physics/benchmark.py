"""Summarize timed Blood frames, with output outside the measured loop."""
import subprocess
import sys

rows = {}
for line in subprocess.check_output([sys.argv[1]], text=True).splitlines():
    n, frame, calls = map(int, line.split())
    rows.setdefault(n, []).append((frame, calls))
assert list(rows) == [50, 500, 4096, 97, 128]
for n, measurements in rows.items():
    assert len(measurements) == 60
    frames, calls = map(sorted, zip(*measurements))
    if n == 128:
        print(f"128 controllers: frame ns p50={frames[29]} p95={frames[56]}")
        continue
    if n == 97:
        print(f"mixed 97 bodies, 64 joints: frame ns p50={frames[29]} p95={frames[56]}")
        continue
    print(f"{n} bodies: frame ns p50={frames[29]} p95={frames[56]}, "
          f"ccd_enabled ns/call p50={calls[29]/n:.1f} p95={calls[56]/n:.1f}")
