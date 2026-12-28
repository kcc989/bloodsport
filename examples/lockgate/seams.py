"""Fixed-grid height changes with full-bake and physical crossing oracles."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import shutil
from statistics import median
from struct import pack, pack_into, unpack_from
from zlib import crc32
from threading import Thread
from time import perf_counter
from playwright.sync_api import sync_playwright
from chunks import assemble, bake, close, drive, folder, geometry, lib, query, span

edit = lib.lockgate_heights
edit.argtypes = span*2 + [c.c_uint32] + span
edit.restype = c.c_int


def scenarios():
    base = geometry(range(1, 9))

    def lift(strip, level, delta):
        data = bytearray(base)
        for i in range(4):
            offset = 52 + (8*strip + 4*level + i)*12
            pack_into("<f", data, offset, unpack_from("<f", data, offset)[0]+delta)
        return bytes(data)

    shifted = bytearray(base)
    pack_into("<f", shifted, 48+16*12, 8.25)
    recipes = [base, lift(2, 0, 1), lift(2, 1, 1), lift(5, 1, 1),
               bytes(shifted), lift(7, 1, 1), geometry(range(1, 8))]
    # Third strip breaks one floor at a time. Sixth strip lies beyond the goal.
    steps = [(4, 16, -1), (5, 16, -1), (6, 16, -1), (0, 0, 0)]
    steps += [(1, 5, -1), (1, 6, 6), (2, 6, 6), (0, 6, 6),
              (3, 6, 6), (0, 6, 6)]*10
    # Deliver one replacement strip for each variant. Verify Blood's
    # assembly independently against the monolithic reference above.
    def packet(i, level=None):
        raw = bytearray(geometry([i]))
        if level is not None:
            for j in range(4):
                offset = 52 + (4*level+j)*12
                pack_into("<f", raw, offset, unpack_from("<f", raw, offset)[0]+1)
        data = pack("<4sII", b"BSC1", 7, i) + raw
        return [i, len(data), crc32(data), list(data)]

    packets = [packet(i) for i in range(1, 9)] + [packet(3, 0), packet(3, 1), packet(6, 1)]
    for index in range(4):
        selected = packets[:8]
        if index:
            part = packets[7+index]
            selected[part[0]-1] = part
        data = b"".join(bytes(part[3]) for part in selected)
        specs = (c.c_uint32*24)(*(v for part in selected for v in part[:3]))
        out = (c.c_uint8*1328)()
        assert assemble(1, 1, 7, specs, 8, data, len(data), out, len(out)) == len(out)
        assert bytes(out) == recipes[index]
        recipes[index] = bytes(out)
    return recipes, steps, packets


def native(recipes, steps):
    path, stats = (c.c_float*96)(), (c.c_float*9)()

    def inspect(key):
        routes = []
        for level in (1, 0):
            n = query(c.byref(key), 1, level, path, 96)
            size = -10000-n if n < -10000 else max(n, 0)
            routes.append([n, list(path[:3*size])])
        body = []
        if n == 2:
            assert drive(.2, 1.4, path, 6, stats, 9)
            body = list(stats)
        return [routes, body]

    live = c.c_uint64()
    assert bake(recipes[0], len(recipes[0]), c.byref(live), 1)
    results = []
    try:
        held = inspect(live)
        for idx, budget, expected in steps:
            data = recipes[idx]
            candidate = c.c_uint64()
            start = perf_counter()
            count = edit(c.byref(live), 1, data, len(data), budget, c.byref(candidate), 1)
            elapsed = (perf_counter()-start)*1000
            assert count == expected, (idx, count, expected)
            if count < 0:
                assert not candidate.value and inspect(live) == held
                continue
            old, live = live, candidate
            assert query(c.byref(old), 1, 0, path, 96) == -4
            oracle = c.c_uint64()
            assert edit(c.byref(old), 1, data, len(data), 16, c.byref(oracle), 1) == -1
            held = inspect(live)
            start = perf_counter()
            assert bake(data, len(data), c.byref(oracle), 1)
            full = (perf_counter()-start)*1000
            try:
                assert inspect(oracle) == held
            finally:
                assert close(c.byref(oracle), 1)
            results.append([held, elapsed, full])
    finally:
        assert close(c.byref(live), 1)
    return results


def main():
    recipes, steps, packets = scenarios()
    ref = native(recipes, steps)
    handler = partial(SimpleHTTPRequestHandler, directory=folder)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
        actual = page.evaluate("async args=>(await import('./seams.mjs')).replay(...args)",
                               [[list(data) for data in recipes], steps, packets])
        browser.close()
        server.shutdown()
    cases = [idx for idx, _, expected in steps if expected >= 0]
    for idx, a, b in zip(cases, ref, actual, strict=True):
        assert a[0] == b[0]
        routes, body = a[0]
        for level, (n, corners) in zip((1, 0), routes):
            if idx == level+1:
                assert n < -10000 and 7.5 <= corners[-3] < 8, (idx, routes)
            else:
                assert n == 2 and corners[-3] == 16
        if idx == 1:
            assert not body
        else:
            assert body[2] and body[6] >= body[5]-2 and body[7:] == [0, 0]
    print("Peak browser cache bytes", max(row[3] for row in actual))
    for name, runs in (("native", ref), ("Chromium", actual)):
        print(name, "median ms 6/16 columns vs full", *(median(row[i] for row in runs[1:]) for i in (1, 2)))


if __name__ == "__main__":
    main()
