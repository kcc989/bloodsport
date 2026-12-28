"""Replace the next two ramp panels between steps or keep both old bindings."""
import ctypes as c
from math import sqrt
from grade import lib, native, recipe, session, span, verify

publish = lib.lockgate_publish_grade
publish.argtypes = (span+[c.c_float])*2+[c.c_uint32]+span*2
publish.restype = c.c_int


def run(slope, after, mode, page):
    base = recipe(slope)
    candidate = recipe(slope, after, mode == 3)
    trace = (c.c_float*7200)()
    stats = (c.c_float*5)()
    code = publish(base, len(base), slope, candidate, len(candidate), after, mode,
                   trace, len(trace), stats, len(stats))
    print("slope", slope, "candidate", after, "mode", mode, "result", code,
          "outcome, X, floors, nav Y", list(stats), flush=True)
    case = ("clear", slope, 3, 10, 0, 0)
    rows = verify(case, code, trace)
    assert stats[0] == mode
    assert (stats[1] > 8) == (mode == 4)
    active = after if mode == 1 else slope
    for x, height in zip((10, 16), stats[2:4], strict=True):
        assert abs(height-(8*slope+(x-8)*active)) < .001
    assert abs(stats[4]-(8*slope+10*active)) < .3
    x, y = rows[-1][1:3]
    assert abs(y-(8*slope+(x-8)*active+.5+.2*sqrt(1+active**2))) < .01
    _, original = native(case)
    count = 30*12 if mode == 1 else len(trace)
    assert list(trace[:count]) == original[:count]
    status, web, report = page.evaluate("args=>window.replay(args)",
        [list(base), slope, list(candidate), after, mode])
    assert status == code
    error = max(abs(a-b) for a, b in zip(list(trace)+list(stats), web+report, strict=True))
    assert error < .001, error
    print("steps", len(rows), "support", sum(row[5]>0 for row in rows),
          "end Y", round(y, 4), "max difference", error, flush=True)


def main():
    with session() as page:
        page.evaluate("""async ()=>{
          const {create}=await import("./engine.mjs");
          const {api,pack,alloc}=await create();
          const p=alloc(7205);
          window.replay=([base,slope,next,after,mode])=>{
            const [old,size,staged,length]=pack(base,next);
            const view=()=>new Float32Array(api.memory.buffer,p,7205);
            view().fill(0);
            const status=api.lockgate_publish_grade(old,size,slope,staged,length,after,mode,p,7200,p+28800,5);
            return [status,[...view().slice(0,7200)],[...view().slice(7200)]];
          };
        }""")
        for slope, after in ((.125,.25), (.125,-.125), (-.125,.125), (-.125,-.25)):
            for mode in range(1, 5):
                run(slope, after, mode, page)


if __name__ == "__main__":
    main()
