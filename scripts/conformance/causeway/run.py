"""Drive an isolated native Causeway project and check its application trace."""
import argparse
import csv
import ctypes as c
import hashlib
import json
import math
from pathlib import Path
from struct import iter_unpack, pack
from zlib import crc32

ROOT = Path(__file__).resolve().parent
COLUMNS = ("x", "y", "target_x", "speed", "left_cell", "reserved_bytes", "contact", "peak_bodies")
ERRORS = {
    -1: "invalid arguments or truncated application data",
    -2: "the catalog requires eight bytes per resource",
    -3: "swap requires room for the incoming slab before eviction",
    -4: "tile budget refused the swap, staged body removed and old route verified",
    -5: "initial speed asset failed validation",
    -18: "invalid navigation chunks or fewer than 448 recipe bytes",
}


def geometry():
    """Five BSC1 envelopes, each with a tagged BSN2 quad in world space."""
    chunks = []
    for i in range(5):
        x = 8 * i
        header = pack("<4sII4s4I3f4I", b"BSC1", 1, i+1, b"BSN2", 12, 6, 0, 0,
                      .25, .125, 45, 32, 4, 1, 1)
        vertices = pack("<12f", x, 0, 0, x, 0, 8, x+8, 0, 8, x+8, 0, 0)
        chunks.append(header + vertices + pack("<8I", 0, 1, 2, 0, 2, 3, 1 << 16, 1 << 16))
    return b"".join(chunks), (c.c_uint32 * 5)(*(crc32(part) for part in chunks))


FILES, CRC = geometry()


def simulate(first, replacement, *, budget=8, chunk=2, changes=2, bodies=4,
             substeps=2, recipe_bytes=448, files=FILES, active=1, delivery=1, channel=-1, receipts=None):
    fn = c.CDLL(str(ROOT / "causeway.so")).crossing
    span = [c.c_void_p, c.c_size_t]
    fn.argtypes = [c.c_uint32] * 2 + span * 2 + [c.c_uint32] + span * 2 + [c.c_uint32] * 5 + [c.c_int32] + span
    fn.restype = c.c_int32
    trace = (c.c_float * (1200 * len(COLUMNS) + 4))()
    ticks = fn(active, delivery, files, len(files), CRC, len(CRC), recipe_bytes,
               first, len(first), replacement, len(replacement),
               budget, chunk, changes, bodies, substeps, channel, trace, len(trace))
    if receipts is not None:
        receipts.extend(map(int, trace[-4:]))
    return ticks, bytes(trace)[:max(0, ticks) * len(COLUMNS) * c.sizeof(c.c_float)]


def inspect_trace(ticks, raw, chunk, express, *, boundary=None):
    rows = list(iter_unpack("=8f", raw))
    assert 0 < len(rows) == ticks <= 1200
    activation = boundary if boundary is not None else 40 + math.ceil(8 / chunk) - 1
    cells, contact, gap, longest = [0], 0, 0, 0
    previous = 2
    returning = False
    for i, row in enumerate(rows):
        x, y, goal, speed, left, reserved, supported, peak = row
        assert all(map(math.isfinite, row))
        assert speed == (6 if express and i >= activation else 4)
        assert reserved == (8 if i < activation else 0)
        assert 0.20 < y < 0.35 and supported in (0, 1)
        if x < previous:
            assert returning or previous >= 37.8
            returning = True
        assert goal == 8 * left + (2 if returning else 14)
        assert (goal - previous) * (x - previous) > 0
        assert 0.05 < abs(x - previous) <= speed / 60 + .002
        assert peak == (4 if left != cells[-1] else 3)
        if left != cells[-1]:
            cells.append(int(left))
        previous = x
        contact += int(supported)
        gap = 0 if supported else gap + 1
        longest = max(longest, gap)
    assert cells == [0, 1, 2, 3, 2, 1, 0] and 2 < previous <= 2.15 and contact > .8 * ticks
    return rows, dict(ticks=ticks, swaps=len(cells)-1, replacement_tick=activation if express else None,
                      contact_ticks=contact, longest_gap_ticks=longest, end_x_m=previous,
                      trace_sha256=hashlib.sha256(raw).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipe-bytes", type=int, default=448, help="assembled BSN2 capacity")
    parser.add_argument("--budget", type=int, default=8, help="catalog bytes")
    parser.add_argument("--chunk", type=int, default=2, help="replacement bytes per tick")
    parser.add_argument("--changes", type=int, default=2, help="tile changes per swap")
    parser.add_argument("--bodies", type=int, default=4, help="maximum simultaneous bodies")
    parser.add_argument("--substeps", type=int, choices=range(1, 9), default=2)
    parser.add_argument("--trace", type=Path, help="new CSV file")
    parser.add_argument("--check", action="store_true", help="also exercise rejected updates and replay")
    parser.add_argument("--stress", action="store_true", help="repeat cold loads, failed swaps and 128 variants")
    args = parser.parse_args()
    if not __debug__:
        parser.error("enable Python assertions for trace checks")
    settings = {k: vars(args)[k] for k in ("budget", "chunk", "changes", "bodies", "substeps", "recipe_bytes")}
    if any(v < 0 or v > 0xffffffff for v in settings.values()) or not args.budget:
        parser.error("use unsigned 32-bit budgets and a nonzero catalog size")
    first, second = [(ROOT / name).read_bytes() for name in ("normal.txt", "express.txt")]
    n, data = simulate(first, second, **settings)
    if n < 1:
        parser.error(ERRORS.get(n, f"simulation invariant failed ({n})"))
    accepted = second == b"speed=6\n"
    rows, report = inspect_trace(n, data, args.chunk, accepted)
    if args.check or args.stress:
        if not accepted:
            parser.error("restore the original express.txt before running conformance checks")
        assert (n, data) == simulate(first, second, **settings)
        for key, value, code in (("budget", 7, -2), ("bodies", 3, -3), ("changes", 1, -4)):
            assert simulate(first, second, **{key: value})[0] == code
        assert simulate(first, second, active=2)[0] == -19
        assert simulate(first, second, recipe_bytes=447)[0] == -18
        assert simulate(first, second, files=FILES[:-1] + b"\x01")[0] == -18
        assert simulate(second, first)[0] == -5
        slow, fallback = simulate(first, b"speed=9\n")
        inspect_trace(slow, fallback, 2, False)
        assert slow > n
        for size in (1, 8):
            inspect_trace(*simulate(first, second, chunk=size), size, True)
        report["corrupt_replacement_ticks"] = slow
    if args.stress:
        for i in range(100):
            assert simulate(first, second, **settings) == (n, data)
            assert simulate(first, second, changes=i % 2)[0] == -4
        for size in range(1, 9):
            for steps in range(1, 9):
                for payload in (second, b"speed=9\n"):
                    result = simulate(first, payload, chunk=size, substeps=steps)
                    inspect_trace(*result, size, payload == second)
        report.update(replays=100, refused_swaps=100, variants=128)
    if args.trace:
        with args.trace.open("x", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(("tick", *COLUMNS))
            writer.writerows((tick, *row) for tick, row in enumerate(rows))
    print(json.dumps(dict(settings=settings, **report), indent=2))


if __name__ == "__main__":
    main()
