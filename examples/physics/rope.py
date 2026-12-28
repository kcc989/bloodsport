"""Reference for the 2 m slack catch, moving supports and pendulum release."""
import ctypes as c
import math
from pathlib import Path
import sys

RATES = (30, 60, 120, 240)


def check(mode, hz, rows):
    assert len(rows) == 8*hz and all(map(math.isfinite, rows))
    length, va, vb, cached = (rows[j::4] for j in range(4))
    if mode == 4:
        # Here the channels are distance, y, squared speed and specific energy.
        stretch = max(length)-2
        loss = 20-cached[-1]
        assert 0 < stretch < .004*30/hz + .0002 and 0 < loss < 1.1 and max(cached) <= 20 + 5/hz
        assert abs(max(vb)-40) < 1 and min(va) < -1.99
        return stretch, loss
    moving = mode in (1, 3)
    pair = mode == 2
    # First measurable change from free velocity. The last solver row
    # impulse can already be zero at the end of the impact frame.
    onset = next(i for i in range(hz) if abs(vb[i]-(-3 if pair else -10*(i+1)/hz)) > .01)
    ideal = 1/3 if pair else (math.sqrt(21)-1)/10 if moving else math.sqrt(.2)
    assert abs((onset+1)/hz-ideal) < 1.1/hz
    for i in range(onset):
        t = (i+1)/hz
        free = 1+3*t if pair else 1+moving*t+5*t*t
        assert abs(length[i]-free) < 1/hz
    assert max(length[:hz]) <= 2.0003 and max(length[hz:3*hz//2]) <= 2.2503
    assert abs(length[-1]-1.95) < 1/hz
    if pair:
        # Inelastic catch. Momentum stays -6 and total kinetic energy falls 9 -> 6 J.
        assert max(abs(a+2*b+6) for a,b in zip(va,vb)) < .001
        assert abs(va[hz-1]+2) < .001 and abs(vb[hz-1]+2) < .001
        assert max(abs(d-2) for d in length[hz:3*hz//2]) < .001
        assert max(.5*a*a+b*b for a,b in zip(va,vb)) < 9.001
    else:
        # Time-averaged rope loading on the 2 kg body via momentum balance.
        force = 20 + 4*(vb[hz-1]-vb[hz//2-1])
        assert abs(force-20) < .001
        assert abs(length[3*hz//2-1]-2.25) < 1/hz
        assert abs(va[hz-1]-moving) < 1e-5
        assert abs(vb[hz-1]-moving) < 8/hz
    return (onset+1)/hz, abs(vb[hz-1]-1)


def verify(traces):
    results = [[check(m,h,traces[4*m+i]) for i,h in enumerate(RATES)] for m in range(5)]
    for rate, single, sub, swing in zip(RATES, results[1], results[3], results[4]):
        assert max(sub[1], single[1]) < 1e-4
        print("Rope Hz, support speed errors (1/4 steps), stretch m, loss J/kg",
              rate, single[1], sub[1], *swing)
    for before, after in zip(results[4],results[4][1:]):
        assert after[0] < before[0] and after[1] < before[1]


def native(path):
    run = c.CDLL(str(Path(path).resolve())).rope_trial
    run.argtypes = [c.c_uint32, c.c_uint32, c.c_void_p, c.c_size_t]
    rows = (c.c_float * 1920)()
    assert run(0, 30, rows, 239) == run(5, 30, rows, 240) == 0
    traces = []
    for m in range(5):
        for h in RATES:
            code = run(m, h, rows, 8*h)
            assert code == 1, (m, h, code)
            traces.append(rows[:8*h])
    verify(traces)
    return traces


def browser(page, path):
    traces = page.evaluate("""async () => {
        async function load(name,env={}) {
            const {instance}=await WebAssembly.instantiate(await(await fetch(name+'.wasm')).arrayBuffer(),{env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app=await load('drop')
        const p=app.blood_alloc(7680,16)
        if(!p) throw Error('allocation')
        const result=[]
        for(let i=0;i<5;i++) for(const h of [30,60,120,240]){
            const code=app.rope_trial(i,h,p,8*h)
            if(code!==1) throw Error('rope '+code)
            result.push(Array.from(new Float32Array(app.memory.buffer,p,8*h)))
        }
        app.blood_free(p,7680)
        return result
    }""")
    verify(traces)
    error = max(abs(a-b) for r,s in zip(traces,native(path)) for a,b in zip(r,s))
    print("Rope cross-host difference", error)
    assert error < .0001


if __name__ == "__main__":
    native(sys.argv[1])
