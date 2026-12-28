"""Two triangular rails compared to their convex envelope."""
import ctypes as c
import math
from pathlib import Path
import sys


def check(rows):
    assert len(rows)==375 and all(map(math.isfinite,rows))
    assert rows[0:2]==[-2,2]
    assert all(abs(t-.475)<.0001 for t in rows[2:4])
    assert all(abs(y-.1)<.0001 for y in rows[4:6])
    assert all(abs(a-b)<.0001 for a,b in zip(rows[6:10],[8,2,0,1/3]))
    assert all(abs(a-b)<.001 for a,b in zip(sorted(rows[10:13]),[11/72,137/24,52/9]))
    assert abs(rows[13]-1.25)<.001 and abs(rows[374]-1)<.005
    assert rows[371]<-2.9 and abs(rows[372]-(.75+.1*math.sqrt(2)))<.005
    assert abs(rows[373]-1.1)<.005
    print("Compound masses, principal inertia, spin, final heights",rows[6:8],rows[10:13],rows[374],rows[371:374])


def native(path):
    run=c.CDLL(str(Path(path).resolve())).compound_trial
    run.argtypes=[c.c_void_p,c.c_size_t]
    rows=(c.c_float*375)()
    assert run(rows,374)==0
    code=run(rows,375)
    assert code==1,code
    check(list(rows))
    return list(rows)


def browser(page,path):
    rows=page.evaluate("""async () => {
        async function load(name,env={}) {
            const {instance}=await WebAssembly.instantiate(await(await fetch(name+'.wasm')).arrayBuffer(),{env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app=await load('drop',await load('solver'))
        const p=app.blood_alloc(375*4,16)
        if(!p) throw Error('allocation')
        const code=app.compound_trial(p,375)
        if(code!==1) throw Error('compound '+code)
        const result=Array.from(new Float32Array(app.memory.buffer,p,375))
        app.blood_free(p,375*4)
        return result
    }""")
    check(rows)
    expected=native(path)
    error=max(abs(a-b) for a,b in zip(rows,expected))
    print("Compound max cross-host absolute difference",error)
    assert error<.0001


if __name__=="__main__":
    native(sys.argv[1])
