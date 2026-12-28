"""Same single-writer schedule over worker reads and in-flight browser fetches."""
from concurrent.futures import ThreadPoolExecutor
import ctypes as c
from pathlib import Path
from threading import Event
from time import monotonic
from struct import pack, unpack
import sys

MEMORY = "--memory" in sys.argv
PAIRS = 8 if MEMORY else 1
CYCLES = 32 if "--stress" in sys.argv else (8 if MEMORY else 1)


def repeated(run, sample):
    # Retain exactly one reference pair. Later traces are discarded before
    # sampling, so history never grows with the number of sessions.
    reference = None
    for i in range(PAIRS):
        current = run(i)
        if reference is None:
            reference = current
        else:
            assert current == reference
        del current
        if MEMORY:
            print("after pair", i+1, sample(), flush=True)
    return reference


class Info(c.Structure):
    _fields_ = [(name, c.c_size_t) for name in (
        "arena", "ordblks", "smblks", "hblks", "hblkhd", "usmblks",
        "fsmblks", "uordblks", "fordblks", "keepcost")]


def linux_memory(trim=False):
    import gc
    gc.collect()
    libc = c.CDLL(None)
    if trim and hasattr(libc, "malloc_trim"):
        libc.malloc_trim(c.c_size_t(0))
    result = {}
    if hasattr(libc, "mallinfo2"):
        libc.mallinfo2.restype = Info
        info = libc.mallinfo2()
        result.update(allocated=info.uordblks, free=info.fordblks, mapped=info.hblkhd)
    fields = Path("/proc/self/smaps_rollup").read_text().splitlines()
    result["rss"] = next(int(line.split()[1])*1024 for line in fields if line.startswith("Rss:"))
    return result


def exercise(call, start, complete, keep):
    revision = 1
    trace = []
    assert call("policy", keep)
    keys = set()
    meshes = set()
    last = None
    contacts = 0

    def step():
        nonlocal last, contacts
        height = call("tick", revision)
        row = call("sample")
        assert len(row) == 12, (len(trace), height, row)
        tick, rev, y, mask, starts, stops, removed, count, left, right, lo, hi = row
        assert tick == len(trace)+1 and rev == revision
        # A body may enter and exit in the same step. The two toggles cancel.
        assert count == mask.bit_count() and (contacts ^ starts ^ stops) == mask, (tick, contacts, row)
        assert not removed & ~stops
        contacts = mask
        if tick > 32:
            assert mask & 1, (tick, row)
        generation = (left, right, lo, hi)
        if last is None or last[0] != rev:
            assert (lo, hi) not in meshes and right not in keys and right != left
            if last and keep:
                assert left == last[1][0] and not removed
            else:
                assert left not in keys
            keys.update([left, right])
            meshes.add((lo, hi))
            last = (rev, generation)
        else:
            assert generation == last[1] and not removed
        trace.append((height, *row[:8]))

    schedule = ("ok", "cancel", "bad", "ok", "cancel", "bad", "ok", "ok")
    for pair, outcome in enumerate(schedule * CYCLES):
        cell = 2 if revision % 2 else 1
        old = call("request")
        start(old, cell)
        new = call("request")
        assert (old, new) == (pair*2+1, pair*2+2)
        start(new, cell)
        assert not call("request") and not call("shutdown")
        if pair:
            assert not call("acquire", 1) and not call("finish", 2)
        if outcome == "cancel":
            assert call("cancel", new) and not call("request")
        for _ in range(4):
            step()
        complete(new, outcome == "bad")
        token = call("acquire", new)
        if outcome == "cancel":
            assert not token
        else:
            assert token == new
            assert not call("acquire", old) and not call("request")
            assert not call("cancel", new) and call("tick", revision) == -1
            assert not call("finish", old)
            assert call("finish", token) == (1 if outcome == "ok" else -1)
            assert not call("finish", token)
            revision += outcome == "ok"
        for _ in range(4):
            step()
        complete(old, False)
        assert not call("acquire", old) and not call("finish", old)
    assert revision == 4*CYCLES+1 == len(meshes)
    assert len(keys) == 2 + 4*CYCLES*(2-keep)
    assert call("shutdown") and not call("request")
    assert not call("sample")
    first = [row[0] for row in trace]
    other = [unpack("<f", pack("<I", row[3]))[0] for row in trace]
    for i in range(0, len(trace), 64):
        assert max(other[i:i+64]) > .65 and other[i+63] < .26
    ends = sum(row[7] & 1 for row in trace)
    assert ends == (0 if keep else 4*CYCLES-1), ends
    print("retain" if keep else "replace", "ticks", len(trace), "floor keys", len(keys),
          "mesh keys", len(meshes), "resting removal events", ends)
    assert first[0] > .99 and first[19] < .5 and min(first) < .251
    assert all(.249 < h <= 1 for h in first) and abs(first[-1] - .25) < .003
    return trace


def native(app, recipe, length, crcs, keep):
    span = [c.c_void_p, c.c_size_t]
    state = (c.c_uint64 * ((app.region_size()+7)//8))()
    app.region_open.argtypes = span*2
    assert app.region_open(state, 1, recipe, length)
    for name in ("request", "shutdown", "tick", "cancel", "acquire", "policy"):
        f = getattr(app, "region_"+name)
        f.argtypes = span if name in ("request", "shutdown") else span+[c.c_uint32]
        f.restype = c.c_float if name == "tick" else c.c_uint32
    app.region_sample.argtypes = span*2
    app.region_finish.argtypes = span + [c.c_uint32] + span*2
    pending = {}
    payload = b""

    def call(name, *args):
        if name == "sample":
            row = (c.c_uint32 * 12)()
            return list(row) if app.region_sample(state, 1, row, 12) else []
        if name == "finish":
            args += (crcs, 3, payload, len(payload))
        return getattr(app, "region_"+name)(state, 1, *args)

    def start(ticket, cell):
        ready, gate = Event(), Event()

        def read():
            first = Path("0.bsc").read_bytes()
            ready.set()
            if not gate.wait(10):
                raise TimeoutError("delivery gate")
            return first + Path(f"{cell}.bsc").read_bytes()

        pending[ticket] = gate, pool.submit(read)
        assert ready.wait(5)

    def complete(ticket, bad):
        nonlocal payload
        gate, job = pending.pop(ticket)
        assert not job.done()
        gate.set()
        payload = job.result(timeout=5)
        if bad:
            payload = payload[:-1]

    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            result = exercise(call, start, complete, keep)
            assert not pending and not app.region_open(state, 1, recipe, length)
            return result
        finally:
            for gate, _ in pending.values():
                gate.set()


def browser(page, pending):
    def call(name, *args):
        return page.evaluate("args => window.delivery(...args)", [name, *args])

    def start(ticket, cell):
        call("start", ticket, cell)
        deadline = monotonic()+5
        while ticket not in pending:
            if monotonic() >= deadline:
                raise TimeoutError("fetch gate")
            page.wait_for_timeout(5)

    def complete(ticket, bad):
        route, path = pending.pop(ticket)
        data = path.read_bytes()
        route.fulfill(body=data[:-1] if bad else data, content_type="application/octet-stream")
        call("complete", ticket)

    capacity = {}

    def run(i):
        full = exercise(call, start, complete, 0)
        call("again")
        stable = exercise(call, start, complete, 1)
        assert not pending
        capacity.update(call("free" if i+1 == PAIRS else "again"))
        return [full, stable]

    return repeated(run, lambda: capacity)
