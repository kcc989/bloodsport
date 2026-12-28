"""Exercise publication while the same ball and navigation window stay live."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gc
import json
from pathlib import Path
import socket
from time import perf_counter_ns, thread_time_ns

from run import ROOT, inspect_trace, simulate

MODES = ("ok", "corrupt", "missing", "late")


def deliver(peer, mode):
    # Only the worker touches these files. The socket is scoped to this trip.
    if peer.recv(1) != b"\x01":
        raise RuntimeError("wrong simulation event")
    old = (ROOT / "express.txt").read_bytes()
    try:
        data = (ROOT / ("absent.txt" if mode == "missing" else "express.txt")).read_bytes()
    except FileNotFoundError:
        data = None
    if mode == "corrupt":
        data = b"speed=9\n"
    # The simulation releases these envelopes at ticks 160 and 260.
    peer.send(b"\x01" + old)
    if mode != "late" and data is not None:
        peer.send(b"\x02" + data)
    peer.send(b"\x03" + old)


def check_marks(mode, marks, *, measured=False):
    stale, staged, late, applied = marks
    assert 160 <= stale < 600 and 260 <= late < 600, (mode, marks)
    if staged:
        assert mode in {"ok", "corrupt"} and stale < staged <= 240, (mode, marks)
    expired = not staged and mode in {"ok", "corrupt"}
    # Reference cases require the intended delivery. During a timed run an
    # overdue candidate must instead reproduce the complete fallback trace.
    assert measured or not expired, (mode, marks)
    assert applied == (240 if mode == "ok" and staged else 0)
    return expired


def inspect_overlap(mode, ticks, raw, marks, *, measured=False):
    expired = check_marks(mode, marks, measured=measured)
    rows, report = inspect_trace(ticks, raw, 8, mode == "ok" and not expired, boundary=240)
    # Cross a real mesh and body transition while waiting for the delivery.
    swaps = [i for i, row in enumerate(rows) if row[7] == 4]
    assert 40 < swaps[0] < marks[0] and rows[159][0] > rows[39][0]
    report.update(expired=expired, first_swap=swaps[0], distance_before_receipt_m=rows[159][0]-rows[39][0],
                  receipt_ticks=marks)
    return report


def native(pool, mode, *, measured=False):
    marks = []
    local, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    with local, peer:
        peer.settimeout(3)
        task = pool.submit(deliver, peer, mode)
        original = (ROOT/"normal.txt").read_bytes()
        start = perf_counter_ns()
        thread = thread_time_ns()
        n, raw = simulate(original, b"", chunk=8,
                          channel=local.fileno(), receipts=marks)
        cpu = (thread_time_ns()-thread)/1e6
        elapsed = (perf_counter_ns()-start)/1e6
        task.result()
    return inspect_overlap(mode, n, raw, marks, measured=measured), elapsed, cpu


def sample(i):
    gc.collect()
    status = Path("/proc/self/status").read_text().splitlines()
    rss = next(int(line.split()[1]) for line in status if line.startswith("VmRSS:"))
    return dict(trips=i, rss_kib=rss, descriptors=len(list(Path("/proc/self/fd").iterdir())))


def benchmark(count):
    with ThreadPoolExecutor(max_workers=1) as pool:
        cases = {mode:native(pool, mode)[0] for mode in MODES}
        assert len({cases[k]["trace_sha256"] for k in MODES[1:]}) == 1
        expirations = 0
        samples, durations, cpu = [sample(0)], [], []
        for i in range(1, count+1):
            mode = MODES[(i-1)%len(MODES)]
            report, ms, thread_ms = native(pool, mode, measured=True)
            expirations += report["expired"]
            target = "late" if report["expired"] else mode
            assert report["trace_sha256"] == cases[target]["trace_sha256"]
            durations.append(ms)
            cpu.append(thread_ms)
            if i%25 == 0 or i == count:
                samples.append(sample(i))
        assert all(m["descriptors"] == samples[0]["descriptors"] for m in samples)
        return dict(cases=cases, memory=samples, trips=count, expirations=expirations,
                    thread_cpu_p95_ms=sorted(cpu)[(95*count-1)//100],
                    trip_p95_ms=sorted(durations)[(95*count-1)//100])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trips", type=int, default=4)
    args = parser.parse_args()
    if not __debug__ or not 1 <= args.trips <= 1000:
        parser.error("enable assertions and choose 1–1000 trips")
    print(json.dumps(benchmark(args.trips), indent=2))
