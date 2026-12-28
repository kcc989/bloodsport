"""Same single-writer schedule over worker reads and in-flight browser fetches."""
from concurrent.futures import ThreadPoolExecutor
import ctypes as c
from pathlib import Path
from threading import Event
from time import monotonic


def exercise(call, start, complete):
    revision = 1
    trace = []
    for outcome in ("ok", "cancel", "bad", "ok", "cancel", "bad", "ok", "ok"):
        cell = 2 if revision % 2 else 1
        old = call("request")
        start(old, cell)
        new = call("request")
        assert new > old > 0
        start(new, cell)
        assert not call("request") and not call("shutdown")
        if outcome == "cancel":
            assert call("cancel", new) and not call("request")
        for _ in range(4):
            trace.append(call("tick", revision))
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
            trace.append(call("tick", revision))
        complete(old, False)
        assert not call("acquire", old) and not call("finish", old)
    assert revision == 5 and call("shutdown") and not call("request")
    assert trace[0] > .99 and trace[19] < .5 and min(trace) < .24
    assert all(.15 < h <= 1 for h in trace) and abs(trace[-1] - .25) < .003
    return trace


def native(app, recipe, length, crcs):
    span = [c.c_void_p, c.c_size_t]
    state = (c.c_uint64 * ((app.region_size()+7)//8))()
    app.region_open.argtypes = span*2
    assert app.region_open(state, 1, recipe, length)
    for name in ("request", "shutdown", "tick", "cancel", "acquire"):
        f = getattr(app, "region_"+name)
        f.argtypes = span if name in ("request", "shutdown") else span+[c.c_uint32]
        f.restype = c.c_float if name == "tick" else c.c_uint32
    app.region_finish.argtypes = span + [c.c_uint32] + span*2
    pending = {}
    payload = b""

    def call(name, *args):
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
            result = exercise(call, start, complete)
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

    result = exercise(call, start, complete)
    assert not pending
    call("free")
    return result
