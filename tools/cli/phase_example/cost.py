"""Compare native thread CPU time in paired marked and plain Blood frames."""
import argparse
import ctypes as c
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import thread_time_ns

U = c.c_uint32
Ids, Geometry = U * 2, c.c_float * 16
PAIRS = 7
STEPS = 8
ACTIONS = [0]*5 + [1, 0, 0]
LABELS = ("controls", "solver", "sense", "geometry")


def sample(app, marked):
    ids, mesh = Ids(), Geometry()
    if app.launch_open(ids, 2) != 1:
        raise ValueError("world initialization failed")
    elapsed, cpu, frames, trace = [], [], [], sha256()
    frame = app.launch_frame if marked else app.launch_plain
    try:
        for jump in ACTIONS:
            start = thread_time_ns()
            if marked:
                app.bs_profile_read(17)
            result = frame(ids, 2, mesh, 1, 576, 220, STEPS, jump)
            frames.append(thread_time_ns() - start)
            if result != 1:
                raise ValueError("frame failed")
            trace.update(bytes(mesh))
            if marked:
                if app.bs_profile_read(16) != 8:
                    raise ValueError("incomplete markers")
                for rows, offset in ((elapsed, 0), (cpu, 18)):
                    stamps = [app.bs_profile_read(offset+i) for i in range(8)]
                    if stamps != sorted(stamps) or stamps[0] != 0:
                        raise ValueError("invalid clock")
                    rows.append(dict(zip(LABELS, [stamps[i+1]-stamps[i] for i in range(0, 8, 2)])))
    finally:
        if app.launch_close(ids, 2) != 1:
            raise ValueError("world cleanup failed")
    return trace.hexdigest(), dict(frame_cpu_ns=frames, elapsed_ns=elapsed, thread_cpu_ns=cpu)


def run(folder, batches=21):
    receipt = json.loads((folder / "solver-build.json").read_bytes())
    path = folder / "libscene.so"
    for name, role in (("libscene.so", "application"), ("libbloodsport_rapier.a", "solver")):
        if sha256((folder / name).read_bytes()).hexdigest() != receipt[role]["sha256"]:
            raise ValueError("stale build receipt")
    app = c.CDLL(str(path.resolve()))
    app.launch_open.argtypes = app.launch_close.argtypes = [Ids, c.c_size_t]
    app.launch_plain.argtypes = app.launch_frame.argtypes = [Ids, c.c_size_t, Geometry, c.c_size_t, U, U, U, U]
    app.bs_profile_read.argtypes, app.bs_profile_read.restype = [U], c.c_uint64
    traces, pairs, deltas = set(), [], []
    for i in range(PAIRS+1):
        pair = {}
        for marked in (True, False) if i % 2 == 0 else (False, True):
            rows = []
            for _ in range(batches):
                digest, row = sample(app, marked)
                traces.add(digest)
                rows.append(row)
            # Keep comparable per-input medians, plus the full paired batch totals.
            result = dict(frame_cpu_ns=[median(v) for v in zip(*(r["frame_cpu_ns"] for r in rows))],
                          batch_totals_ns=[sum(r["frame_cpu_ns"]) for r in rows])
            if marked:
                for clock in ("thread_cpu_ns", "elapsed_ns"):
                    result[clock] = [{key: median(r[clock][j][key] for r in rows) for key in LABELS}
                                     for j in range(len(ACTIONS))]
            pair["marked" if marked else "plain"] = result
        if i:
            pairs.append(pair)
            a, b = [median(pair[k]["batch_totals_ns"]) for k in ("marked", "plain")]
            deltas.append((a-b)/len(ACTIONS))
    if len(traces) != 1:
        raise ValueError("geometry trace changed")
    return dict(format="physics-marker-cost.1", receipt=receipt, warmup_pairs=1, batches=batches,
                mesh_trace_sha256=traces.pop(), pairs=pairs, delta_ns_per_frame=deltas,
                median_delta_ns_per_frame=median(deltas), scope="native thread CPU, reset and frame only")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--single", action="store_true", help="one sequence per side for slow candidates")
    args = parser.parse_args()
    print(json.dumps(run(args.folder, 1 if args.single else 21)))
