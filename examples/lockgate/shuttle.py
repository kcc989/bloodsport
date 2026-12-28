"""Repeated single-writer publication while three dynamic capsules shuttle."""
import ctypes as c
from math import isfinite
from grade import lib, recipe, session, span

run = lib.lockgate_shuttle
run.argtypes = [c.c_uint32]*4+span*3+[c.c_uint32]*2+[c.c_float]+span
run.restype = c.c_int
recipes = [recipe(.125), recipe(.125,.25), recipe(.125,-.125)]


def native(cadence, expiry, look=.75):
    trace = (c.c_float*48000)()
    args = [item for data in recipes for item in (data,len(data))]
    code = run(0,0,0,0,*args,cadence,expiry,look,trace,len(trace))
    return code, list(trace)


def main():
    with session() as page:
        page.evaluate("""async bytes=>{
          const {create}=await import("./engine.mjs");
          const {api,adoptRecipe,alloc,close}=await create();
          const p=alloc(48000);
          window.shuttle=([cadence,expiry,look])=>{
            const keys=[0,1,1,2].map(i=>adoptRecipe(Uint8Array.from(bytes[i])));
            const view=()=>new Float32Array(api.memory.buffer,p,48000);
            view().fill(0);
            try{
              const code=api.lockgate_shuttle(...keys,0,0,0,0,0,0,cadence,expiry,look,p,48000);
              return [code,[...view()],keys.map(key=>!!api.lockgate_chunk_close(key))];
            }catch(e){keys.forEach(key=>api.lockgate_chunk_close(key));throw e}
          };
          window.finish=close;
        }""", list(map(list, recipes)))
        try:
            for args in [(1,800,.75), (10,800,.75), (50,800,.75),
                         (10,100,.75), (10,270,.75), (10,800,0)]:

                code, ref = native(*args)
                status, web, live = page.evaluate("args=>window.shuttle(args)", args)
                error = max(abs(a-b) for a,b in zip(ref,web,strict=True))
                print(args, code,status, live,error, flush=True)
                verify(args,code,ref)
                assert code == status and error < .001
                if code == 1:
                    assert live == [False, False, False, True]
                else:
                    assert live == [True, args[1] != 270, True, True]
        finally:
            page.evaluate("()=>window.finish()")


def verify(args, code, trace):
    cadence, expiry, look = args
    assert all(map(isfinite, trace))
    rows = []
    for i in range(0,len(trace),20):
        rows.append(trace[i:i+20])
        if trace[i+1] in (5,6):
            assert not any(trace[i+20:])
            break
    events = [(t, row[:5]) for t,row in enumerate(rows) if row[1] not in (0,2)]
    print("events", events, "support", [sum(r[j]>.85 for r in rows) for j in (8,13,18)],
          "pair contacts", sum(r[3] for r in rows), flush=True)
    assert code == (2 if expiry < 800 or not look else 1)
    expected = [1,3,4,1,4,6] if code == 1 else ([1,3,5] if expiry == 270 else [1,5])
    assert [r[1] for t,r in events] == expected
    for j in (8,13,18):
        assert sum(r[j]>.85 for r in rows) > .9*len(rows)
    revision = 0
    for row in rows:
        assert row[0] == revision and row[3] == 0
        assert row[2] == sum(row[j]+.2 >= 8 for j in (5,10,15))
        if row[1] in (2,3,4):
            assert row[4]%cadence == 0 and (row[2]>0) == (row[1]==2)
        if row[1] in (1,6):
            for j in (5,10,15):
                target = 1+(row[j]-8)*(.125,.25,-.125)[revision]+.7
                assert abs(row[j]-18) < .051 and abs(row[j+1]-target) < .02
                assert row[j+3]>.85 and abs(row[j+4])<=.25
        if row[1] == 4:
            revision += 1
        if row[1] == 5:
            assert row[4] == expiry and (row[2] == 0) == (expiry == 270)
    if code == 1:
        assert {row[2] for row in rows if row[1]==2} == {1,2,3}


if __name__ == "__main__":
    main()
