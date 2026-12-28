"""Compare height-patch strategies over caller-supplied route distributions."""
import argparse
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import shutil
from statistics import median
from struct import pack_into
from threading import Thread
from playwright.sync_api import sync_playwright
from chunks import folder, geometry, lib, span
from transfer import setup

run = lib.lockgate_terrain_spans
run.argtypes = [c.c_uint32]+span*2+[c.c_uint32]*2+span*3
run.restype = c.c_bool

# Edit the lower deck only. Both decks share the same column generation.
edits = [2, 24]


def terrain():
    base = geometry(range(1, 33))
    recipes = [base]
    for strip in edits:
        data = bytearray(base)
        for j in range(4):
            pack_into("<f", data, 52+12*(8*strip+j), 1.)
        recipes.append(bytes(data))
    return recipes


def cases():
    # Offset coincident bodies on the same floor without changing tile order.
    for length in (4, 12, 52, 108):
        for spread in (False, True):
            if spread and length == 108:
                continue
            count = (108-length)//4+1 if spread else 1
            starts = [18+4*(i%count)+.5*(i//100) for i in range(200)]
            yield ("spread" if spread else "common")+str(length), 1, 0, [(x, x+length) for x in starts]
    yield "mixed52", 1, 0, [(2, 54)]*100+[(70, 122)]*100
    spans = [(2+.5*(i//100), 110+.5*(i//100)) for i in range(200)]
    yield "early108", 1, 0, spans
    yield "late108", 2, 0, spans
    for x in (18, 22):
        for policy in (1, 2, 3, 4):
            yield f"exit{30-x}-{policy}", 1, policy, [(2, 14)]*100+[(x, 30)]*50+[(70, 122)]*50


def verify(spans, strip, shared, mode, trace, stats):
    retained = moving = 0
    for i, (start, end) in enumerate(spans):
        # All starts and ends lie strictly inside a column. The edited strip
        # dirties one column on either side, including every vertical layer.
        touches = start//4 <= strip+1 and end//4 >= strip-1
        transfer = mode == 2 and not touches
        blocked = i%100 < 50 and start < 4*strip and end > 4*(strip+1)
        assert stats[12+i] != 0 and (stats[12+i] < 0) == transfer, (i, stats[12+i], start, end)
        retained += transfer
        moving += not blocked
        row = trace[9*i:9*i+9]
        if blocked:
            assert row[:6] == [0]*6 and row[6] == start
        else:
            assert abs(row[0]-start) < .001 and abs(row[3]-end) < .001
            if shared and 100 <= i < 150:
                assert (row[6]-30)**2+(row[8]-4)**2 <= .01001
            else:
                assert all(abs(a-b)<.002 for a,b in zip(row[3:6], row[6:])), (i, row)
    assert trace[-2:] == [retained, moving]
    if shared:
        assert stats[6] == 50 and stats[9] == (98 if shared%2 == 0 else 0)


def measure(page, recipes, case, repeats):
    name, edit, shared, spans = case
    flat = [x for pair in spans for x in pair]
    args = (c.c_float*400)(*flat)
    base, change = recipes[0], recipes[edit]
    samples = {"native": [], "Chromium": []}
    oracle = {}
    for trial in range(repeats+1):
        pair = {host: {} for host in samples}
        # Fresh full bake as the correctness oracle. Pair the two incremental
        # strategies with identical six-column updates, alternating order.
        order = (0, 1, 2) if trial == 0 else ((1, 2) if trial%2 else (2, 1))
        for mode in order:
            trace, stats = (c.c_float*1802)(), (c.c_float*213)()
            assert run(0, base, len(base), change, len(change), mode, shared, args, 400,
                       trace, len(trace), stats, len(stats)), (name, mode)
            if mode == 2:
                kept = int(trace[-2])
            web, browser_stats, publish = page.evaluate("a=>window.measure(a)", [edit, mode, shared, flat])
            assert all(abs(a-b)<.0001 for a,b in zip(trace, web, strict=True)), name
            assert list(stats[6:]) == browser_stats[6:], name
            for host, body, row in (("native", list(trace), list(stats)), ("Chromium", web, browser_stats)):
                verify(spans, edits[edit-1], shared, mode, body, row)
                state = body[:-2], row[6:12]+[row[212]], list(map(abs, row[12:212]))
                if not mode:
                    oracle[host] = state
                assert state == oracle[host], (name, host)
                pair[host][mode] = (sum(row[:5]), row[2], row[3], row[5], publish)
        if trial:
            for host in samples:
                samples[host].append(pair[host])
    # Count distinct directed transitions on the requested straight XZ
    # spans by deck and row. This is an overlap proxy, not a cache counter.
    crossings = [(i%100//50, int((1.06+(i%50)*.12)//4), x)
                 for i,(a,b) in enumerate(spans) for x in range(int(a//4), int(b//4))]
    print(name, "median polygons", median(oracle["native"][2]), "unique/total X seams",
          len(set(crossings)), len(crossings), "kept/moving", [kept, int(trace[-1])], "exit", list(stats[6:11]), "post contacts", stats[212])
    for host, pairs in samples.items():
        delta = [p[2][0]-p[1][0] for p in pairs]
        print(host, "replan/selective us", *(median(p[m][0] for p in pairs) for m in (1, 2)),
              "paired delta", median(delta), "range", min(delta), max(delta),
              "wins", sum(d<0 for d in delta), "/", repeats,
              "claims, remaining plans, physics us", *(median(p[2][i] for p in pairs) for i in (1, 2, 3)),
              "publication us", median(p[2][4] for p in pairs) if host == "Chromium" else "-", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairs", type=int, default=8)
    count = parser.parse_args().pairs
    if not 1 <= count <= 100:
        parser.error("Choose 1 to 100 pairs")
    recipes = terrain()
    handler = partial(SimpleHTTPRequestHandler, directory=folder)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
        setup(page, recipes)
        try:
            for case in cases():
                measure(page, recipes, case, count)
        finally:
            page.evaluate("()=>window.finish()")
            browser.close()
            server.shutdown()


if __name__ == "__main__":
    main()
