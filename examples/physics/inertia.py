"""Verify I times measured angular velocity against three known impulses."""
import ctypes as c
import math
from pathlib import Path
import sys


def check(mode, rows):
    sample, baked = divmod(mode, 2)
    assert len(rows) == 17 and all(map(math.isfinite, rows))
    m = [1, 1, 2][sample]
    n = [1, 3, 2 * (2 * 1 * .25)][sample]
    d = (2, 1, .5) if sample else (2, 0, 0)
    expected = [m + n] + [x * n / (m + n) for x in d]
    assert max(abs(a - b) for a, b in zip(rows, expected)) < 1e-5
    # Rotate the principal moments of the second box by 45 degrees about Z.
    x, y, z = (2, 1, .25) if sample else (1, 1, 1)
    a, b, c = [n * t / 12 for t in (y*y+z*z, x*x+z*z, x*x+y*y)]
    box = [[(a+b)/2, (a-b)/2, 0], [(a-b)/2, (a+b)/2, 0], [0, 0, c]]
    # Two-body reduced mass form. The positive sign fingerprints Parry 0.17.6.
    mu = m * n / (m + n)
    for i in range(3):
        box[i][i] += m / 6 + mu * sum(t*t for t in d)
        for j in range(3):
            box[i][j] += (-1 if baked else 1) * mu * d[i] * d[j]
    residual = max(abs(sum(box[i][j] * rows[4+3*k+j] for j in range(3)) - (i == k))
                   for i in range(3) for k in range(3))
    assert residual < (0.005 if baked else 5e-5), (mode, residual)
    assert abs(sum(v*v for v in rows[13:]) - 1) < 1e-5
    return residual


def native(path):
    run = c.CDLL(str(Path(path).resolve())).inertia_trial
    run.argtypes = [c.c_uint32, c.c_void_p, c.c_size_t]
    rows = (c.c_float * 17)()
    assert run(0, rows, 16) == run(6, rows, 17) == 0
    result = []
    for mode in range(6):
        code = run(mode, rows, 17)
        assert code == 1, (mode, code)
        result.append(list(rows))
    print("Inertia max impulse residual", max(check(i, r) for i, r in enumerate(result)))
    return result


def browser(page, path):
    rows = page.evaluate("""async () => {
        async function load(name,env={}) {
            const {instance}=await WebAssembly.instantiate(await(await fetch(name+'.wasm')).arrayBuffer(),{env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app=await load('drop',await load('solver'))
        const p=app.blood_alloc(68,16)
        if(!p) throw Error('allocation')
        const result=[]
        for(let i=0;i<6;i++){
            const code=app.inertia_trial(i,p,17)
            if(code!==1) throw Error('inertia '+code)
            result.push(Array.from(new Float32Array(app.memory.buffer,p,17)))
        }
        app.blood_free(p,68)
        return result
    }""")
    print("Inertia browser impulse residual", max(check(i, r) for i, r in enumerate(rows)))
    error = max(abs(a-b) for r, s in zip(rows, native(path)) for a, b in zip(r, s))
    print("Inertia max cross-host difference", error)
    assert error < 1e-4


if __name__ == "__main__":
    native(sys.argv[1])
