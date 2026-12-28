"""Compare live Detour corridors with support and obstruction on Rapier ramps."""
import ctypes as c
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import shutil
from struct import pack
from threading import Thread
from playwright.sync_api import sync_playwright
from chunks import folder, lib, span

grade = lib.lockgate_grade
grade.argtypes = [c.c_uint32]+span+[c.c_float]*4+[c.c_uint32]+span
grade.restype = c.c_int


def recipe(slope, after=None, gap=False):
    xyz, indices = [], []
    seam = 12 if after is None else 14
    for left, right in ((0, 8), (8, seam), (seam, 20)):
        if gap and left == 8:
            continue
        first = len(xyz)//3
        for x, z in ((left, 0), (left, 8), (right, 8), (right, 0)):
            xyz.extend([x, slope*x if after is None or x <= 8 else 8*slope+(x-8)*after, z])
        indices.extend(first+i for i in (0, 1, 2, 0, 2, 3))
    return (pack("<4s4I3f4I", b"BSN2", len(xyz), len(indices), 0, 0, .25, .125, 45, 16, 12, 2, 1)
            + pack(f"<{len(xyz)}f{len(indices)}I{len(indices)//3}I", *xyz, *indices, *([65536]*(len(indices)//3))))


def cases():
    yield "flat free", 0, 3, 0, 0, 0
    yield "axial only", 0, 3, 10, 0, 3
    yield "permanent gap", .125, 3, 10, 1.5, 4
    yield "flat supported", 0, 3, 10, 0, 0
    for slope in (.125, .25, -.25):
        yield "clear", slope, 3, 10, 0, 0
        yield "gate", slope, 3, 10, 0, 1
        yield "wait gate", slope, 3, 10, 1.5, 1
        yield "gap", slope, 3, 10, 0, 2
        yield "wait gap", slope, 3, 10, 1.5, 2
    yield "low drive", .25, 3, 1, 1.5, 0
    yield "late gate", -.25, 3, 10, .3, 1
    yield "late gap", -.25, 3, 10, .3, 2


def native(case):
    data = recipe(case[1])
    trace = (c.c_float*7200)()
    result = grade(0, data, len(data), *case[1:], trace, len(trace))
    return result, list(trace)


def verify(case, code, trace):
    rows = [trace[j:j+12] for j in range(0, 7200, 12) if trace[j]]
    name, slope, speed, traction, lookahead, scenario = case
    assert rows and code in (1, 2, 3), case
    assert [r[0] for r in rows] == list(range(1, len(rows)+1))
    assert all(r[11] == 1 for r in rows), case
    if traction:
        assert all(abs(r[8]) <= traction*.02+.00001 for r in rows)
        assert all(rows[i-1][5] > 0 or row[8] == 0 for i,row in enumerate(rows) if i)
        assert rows[0][8] == 0
    if name in ("gap", "low drive", "late gap"):
        assert code == 2 and rows[-1][2] < rows[-1][1]*slope-.5
        if name == "low drive":
            assert rows[-1][1] < 0
        else:
            assert 8 < rows[-1][1] < 12
    elif name in ("permanent gap", "axial only"):
        assert code == 3 and len(rows) == 600
        if scenario == 4:
            assert max(r[1] for r in rows) < 8 and rows[-1][7] == 2
        else:
            assert abs(rows[-1][3]-4) > .5
    else:
        assert code == 1 and abs(rows[-1][1]-18)<.04 and abs(rows[-1][3]-4)<.01
        if traction:
            assert rows[-1][5] > .85 and sum(r[5]>0 for r in rows) > .9*len(rows)
        else:
            assert not any(r[5] for r in rows)
    if name in ("gate", "late gate"):
        assert any(r[6] for r in rows)
    else:
        assert not any(r[6] for r in rows)
    if lookahead and scenario in (1, 2):
        assert any(r[7] == scenario for r in rows)
    if name in ("wait gate", "wait gap"):
        assert rows[-1][7] == 0 and rows[-1][0] > 210
    return rows


def show(case, code, rows):
    print(case[0], case[1], "status", code, "steps", len(rows), "support",
          sum(r[5] > 0 for r in rows), "gate", sum(r[6] for r in rows),
          "wait", sum(r[7]>0 for r in rows), "end", [round(v, 3) for v in rows[-1][1:4]],
          "max dv", round(max(abs(r[8]) for r in rows), 4), "nav", min(r[11] for r in rows), flush=True)


@contextmanager
def session():
    handler = partial(SimpleHTTPRequestHandler, directory=folder)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
        try:
            yield page
        finally:
            browser.close()
            server.shutdown()


def main():
    with session() as page:
        page.evaluate("""async ()=>{
          const {create}=await import("./engine.mjs");
          const {api,adoptRecipe,alloc,close}=await create();
          const p=alloc(7200);
          window.replay=([data,args])=>{
            const key=adoptRecipe(Uint8Array.from(data));
            const view=()=>new Float32Array(api.memory.buffer,p,7200);
            view().fill(0);
            try{
              const status=api.lockgate_grade(key,0,0,...args,p,7200);
              return [status,[...view()]];
            }finally{api.lockgate_chunk_close(key)}
          };
          window.finish=close;
        }""")
        try:
            for case in cases():
                code, ref = native(case)
                rows = verify(case, code, ref)
                status, web = page.evaluate("args=>window.replay(args)", [list(recipe(case[1])), case[1:]])
                verify(case, status, web)
                assert code == status and max(abs(a-b) for a,b in zip(ref, web, strict=True)) < .001, case
                show(case, code, rows)
        finally:
            page.evaluate("()=>window.finish()")


if __name__ == "__main__":
    main()
