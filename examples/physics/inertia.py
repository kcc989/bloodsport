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
    rows, resized = page.evaluate("""async () => {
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
        const q=app.blood_alloc(272,16)
        if(!q) throw Error('allocation')
        const resized=[]
        for(let i=0;i<2;i++){
            const code=app.rebake_trial(i,q,68)
            if(code!==1) throw Error('rebake '+code)
            resized.push(Array.from(new Float32Array(app.memory.buffer,q,68)))
        }
        app.blood_free(q,272)
        return [result,resized]
    }""")
    print("Inertia browser impulse residual", max(check(i, r) for i, r in enumerate(rows)))
    error = max(abs(a-b) for r, s in zip(rows, native(path)) for a, b in zip(r, s))
    print("Inertia max cross-host difference", error)
    assert error < 1e-4


    print("Rebake browser momentum residual", check_rebake(1, resized[1]))
    check_rebake(0, resized[0])
    error = max(abs(a-b) for r,s in zip(resized, rebake_native(path)) for a,b in zip(r,s))
    print("Rebake cross-host difference", error)
    assert error < 1e-4


def check_rebake(mode, rows):
    assert len(rows) == 68 and all(map(math.isfinite, rows))
    mass, cx, vx, vy, vz, wx, wy, wz = rows[:8]
    assert abs(mass - 3) < 1e-6 and abs(cx - 4/3) < 1e-6
    if mode == 0:
        assert rows[2:8] == [3, 2, 1, 1, 2, 3]
        return 0
    # Body +90 deg Z places the second center on world +Y. The larger
    # 2 kg box is at +135 deg with principal moments (1/3, 5/6, 5/6).
    # Add the cube's 1/6 and the reduced mass shift (2/3)*2^2 on X,Z.
    px, py, pz = mass * vx, mass * vy, mass * vz
    spin = [41/12 * wx + wy/4, wx/4 + 3/4 * wy, 11/3 * wz]
    # Compare total angular momentum about the unchanged body origin.
    before = [7/3 + 2, 2/3, 7 - 6]
    after = [spin[0] + cx*pz, spin[1], spin[2] - cx*px]
    error = max(abs(a-b) for a,b in zip([6,4,2] + before, [px,py,pz] + after))
    assert error < 2e-5, (error, before, after)
    return error


def rebake_native(path):
    run = c.CDLL(str(Path(path).resolve())).rebake_trial
    run.argtypes = [c.c_uint32, c.c_void_p, c.c_size_t]
    rows = (c.c_float * 68)()
    assert run(2, rows, 68) == run(0, rows, 67) == 0
    result = []
    for mode in range(2):
        code = run(mode, rows, 68)
        assert code == 1, (mode, code)
        result.append(list(rows))
    print("Rebake native momentum residual", check_rebake(1, result[1]))
    check_rebake(0, result[0])
    return result


if __name__ == "__main__":
    native(sys.argv[1])
    rebake_native(sys.argv[1])
