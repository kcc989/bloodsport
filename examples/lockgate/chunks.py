"""Asynchronous geometry windows on two levels vs one independent full bake."""
import asyncio
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
from statistics import median
from struct import pack
from threading import Thread
from time import perf_counter
from zlib import crc32
from playwright.sync_api import sync_playwright

folder = Path(__file__).resolve().parents[2]/"target/lockgate"
lib = c.CDLL(str(folder/"run.so"))
span = [c.c_void_p, c.c_size_t]
assemble = lib.lockgate_chunks
assemble.argtypes = [c.c_uint32]*3 + span*3
bake = lib.lockgate_chunk_open
bake.argtypes = span*2
bake.restype = c.c_bool
close = lib.lockgate_chunk_close
close.argtypes = span
close.restype = c.c_bool
query = lib.lockgate_chunk_query
query.argtypes = span + [c.c_uint32] + span
drive = lib.lockgate_drive
drive.argtypes = [c.c_float]*2 + span*2
drive.restype = c.c_bool


def geometry(ids, lift=0):
    xyz, indices, tags = [], [], []
    for i in ids:
        edge = 4*(i-1)
        for upper in (0, 1):
            base = len(xyz)//3
            for x, z in ((edge, 0), (edge, 8), (edge+4, 8), (edge+4, 0)):
                xyz.extend([x, lift+upper*(5+x/8), z])
            indices.extend(base+j for j in (0, 1, 2, 0, 2, 3))
            tags.extend([65536*(upper+1)+upper]*2)
    return (pack("<4s4I3f4I", b"BSN2", len(xyz), len(indices), 0, 0, .25, .125, 45, 16, 12, 2, 1)
            + pack(f"<{len(xyz)}f", *xyz) + pack(f"<{len(indices)+len(tags)}I", *indices, *tags))


def cook():
    manifest = {}
    for i in range(1, 10):
        ident = 3 if i == 9 else i
        packet = pack("<4sII", b"BSC1", 7, ident) + geometry([ident], 2 if i == 9 else 0)
        (folder/f"part-{i}.bsc").write_bytes(packet)
        manifest[i] = [ident, len(packet), crc32(packet)]
    (folder/"full.bsn").write_bytes(geometry(range(1, 9)))
    return manifest


async def native(manifest, windows):
    live = None
    path, stats = (c.c_float*96)(), (c.c_float*9)()
    output = (c.c_uint8*848)()
    results = []

    def inspect():
        routes = []
        for level in (1, 0):
            n = query(c.byref(live), 1, level, path, 96)
            size = -10000-n if n < -10000 else max(n, 0)
            routes.append([n, list(path[:3*size])])
        body = []
        if n > 0:
            assert drive(.2, 1.4, path, 3*n, stats, 9)
            body = list(stats)
        return [routes, body]

    async def receive(ids):
        assert len(ids) <= 5 and sum(manifest[i][1] for i in ids) <= 1100
        def read(i):
            with (folder/f"part-{i}.bsc").open("rb") as f:
                data = f.read(manifest[i][1]+1)
                assert len(data) == manifest[i][1]
                return data
        return b"".join(await asyncio.gather(*(asyncio.to_thread(read, i) for i in ids)))

    try:
        delayed = asyncio.create_task(receive([1]))
        for epoch, ids in enumerate(windows, 2):
            if ids:
                data = await receive(ids)
                specs = (c.c_uint32*(3*len(ids)))(*(x for i in ids for x in manifest[i]))
                if epoch == 6:
                    held = inspect()
                    old = await delayed
                    c.memset(output, 99, len(output))
                    for active in (0, epoch):
                        assert assemble(active, 1, 7, specs, 1, old, len(old), output, len(output)) == -1
                    assert assemble(epoch, epoch, 8, specs, len(ids), data, len(data), output, len(output)) == -1
                    bad = data[:-1]+bytes([data[-1]^1])
                    assert assemble(epoch, epoch, 7, specs, len(ids), bad, len(bad), output, len(output)) == -4
                    assert all(v == 99 for v in output) and inspect() == held
            else:
                data = (folder/"full.bsn").read_bytes()
            start = perf_counter()
            candidate = c.c_uint64()
            size = assemble(epoch, epoch, 7, specs, len(ids), data, len(data), output, len(output)) if ids else len(data)
            assert size > 0 and bake(output if ids else data, size, c.byref(candidate), 1)
            previous, live = live, candidate
            if previous:
                assert close(c.byref(previous), 1)
                assert query(c.byref(previous), 1, 0, path, 96) == -4
            elapsed = (perf_counter()-start)*1000
            results.append([elapsed, inspect()])
        return results
    finally:
        if live:
            assert close(c.byref(live), 1)


def main():
    manifest = cook()
    split, joined = [1, 2, 4, 5], [1, 2, 3, 4, 5]
    windows = [[1, 2], [1, 2, 9, 4, 5]] + [split, joined]*12 + [[]]*12
    ref = asyncio.run(native(manifest, windows))
    print("native missing/cliff/gap/join", [result for _, result in ref[:4]], flush=True)
    handler = partial(SimpleHTTPRequestHandler, directory=folder)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
        actual = page.evaluate("async args=>(await import('./chunks.mjs')).run(...args)",
                               [{str(k): v for k, v in manifest.items()}, windows])
        browser.close()
        server.shutdown()
    for i, ids in enumerate(windows):
        routes, body = ref[i][1]
        assert actual[i][1] == ref[i][1], (actual[i], ref[i])
        for code, corners in routes:
            if i == 0:
                assert code == 0
            elif ids and 3 not in ids:
                assert code < -10000 and 7 <= corners[-3] < 8
            else:
                assert code == 2 and ref[i][1] == ref[-1][1]
                assert body[2] and body[6] >= body[5]-2 and body[7:] == [0, 0]
        if i:
            assert min(routes[0][1][1::3]) > 5 and max(routes[1][1][1::3]) < .2
    print("WASM capacities",actual[3][2],actual[25][2],actual[-1][2])
    for name, runs in (("native", ref), ("Chromium", actual)):
        print(name, "median ms split/join/full", *(median(row[0] for row in group)
              for group in (runs[2:26:2], runs[3:26:2], runs[26:])))


if __name__ == "__main__":
    main()
