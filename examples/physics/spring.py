"""Compare two radial oscillators to the continuous damped solution."""
import ctypes as c
import math
from pathlib import Path
import sys


def check(mode, rows):
    assert len(rows) == 840 and all(map(math.isfinite, rows))
    # Reduced masses are 2 kg (fixed endpoint) and 1 kg (two 2 kg bodies).
    mu = 2 - mode
    decay = 6 / (2 * mu)
    omega = math.sqrt(72 / mu - decay**2)
    errors = []
    for i in range(240):
        length, ax, bx = rows[3*i:3*i+3]
        t = (i+1) / 120
        reference = 2 + (1-2*mode) * math.exp(-decay*t) * (
            math.cos(omega*t) + decay/omega * math.sin(omega*t))
        errors.append(abs(length-reference))
        assert abs(bx-ax-.6*length) < 1e-5
        if mode:
            assert abs((ax+bx)/2-.3) < 1e-5
        else:
            assert ax == 0
    # The error is in proportion to the step, which has four parts.
    assert max(errors) < .021
    # The retuned motor stays saturated for this half-second window.
    force_error = max(abs(f-4) for f in rows[721::2])
    assert force_error < .0001 and rows[838] > rows[717] + .3
    print("Spring", mode, "peak distance error (m)", max(errors), "force error (N)", force_error)


def native(path):
    run = c.CDLL(str(Path(path).resolve())).spring_trial
    run.argtypes = [c.c_uint32, c.c_void_p, c.c_size_t]
    rows = (c.c_float * 840)()
    assert run(0, rows, 839) == run(2, rows, 840) == 0
    result = []
    for mode in range(2):
        code = run(mode, rows, 840)
        assert code == 1, (mode, code)
        check(mode, rows)
        result.append(list(rows))
    return result


def browser(page, path):
    rows = page.evaluate("""async () => {
        async function load(name,env={}) {
            const {instance}=await WebAssembly.instantiate(await(await fetch(name+'.wasm')).arrayBuffer(),{env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app=await load('drop')
        const p=app.blood_alloc(3360,16)
        if(!p) throw Error('allocation')
        const result=[]
        for(let i=0;i<2;i++){
            const code=app.spring_trial(i,p,840)
            if(code!==1) throw Error('spring '+code)
            result.push(Array.from(new Float32Array(app.memory.buffer,p,840)))
        }
        app.blood_free(p,3360)
        return result
    }""")
    for mode, trace in enumerate(rows):
        check(mode, trace)
    error = max(abs(a-b) for r,s in zip(rows, native(path)) for a,b in zip(r,s))
    print("Spring cross-host difference", error)
    assert error < .0001


if __name__ == "__main__":
    native(sys.argv[1])
