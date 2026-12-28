"""Replay solver traces twice per target, checking physical bounds independently."""
import base64
import ctypes as c
import math
from pathlib import Path
import struct
import time

ROWS = 2048
WIDTH = 12
SIZE = ROWS*WIDTH
NAMES = ["deck", "wedge", "discrete", "ccd1", "ccd4", "matched", "budget", "pass", "joint",
         "linear-B", "linear-S", "accel-B", "accel-S", "spin-B", "spin-S"]


def scenarios():
    for scene in range(len(NAMES)):
        for varying in (0, 1):
            for steps in ((1, 4) if scene != 6 and scene < 9 else (1,)):
                yield scene, varying, steps


def inspect(case, data):
    scene, varying, steps = case
    values = struct.unpack(f"<{SIZE}f", data)
    assert all(map(math.isfinite, values)), case
    columns = [values[i::WIDTH] for i in range(WIDTH)]
    x, y, z, vx, vy, vz, energy, hits, a, b, d, e = columns
    count = sum(n > 0 for n in hits)
    peak = max(energy)
    if scene >= 9:
        # Z fields carry cast fraction and observed step call count for these planar scenes.
        accepted = sum(t > 0 for t in z)
        assert all(t == 0 or (0 < t < 1 and i%8 == 0) for i,t in enumerate(z))
        depth = -min(min(a), min(b))
        assert count > 1200 and sum(e) >= 500
        assert peak < (240 if scene >= 13 else .09)
        if scene%2 == 0:
            assert accepted >= 200 and sum(vz) == ROWS + 256 + accepted
            assert sum(d) == ROWS + accepted*2 + (256-accepted)*256
            assert depth < (.016 if scene >= 13 else .003)
        else:
            assert accepted == 0 and sum(vz) == ROWS and sum(d) > 45000
            assert .018 < depth < .025
        detail = (f"depth {depth:.6f} steps {sum(d):.0f} calls {sum(vz):.0f} "
                  f"events {sum(e):.0f} accepted {accepted}")
    elif scene in (0, 5):
        drift = max(map(math.hypot, d, e))
        assert count == ROWS and min(y) > .19 and max(y) < .21
        assert min(a) > -.005 and peak < .5 and drift < .45
        detail = f"depth {-min(a):.6f} slip {max(b):.6f} drift {drift:.6f}"
    elif scene in (1, 7, 8):
        depth = -min(min(a), min(b))
        assert count == ROWS and depth < .002 and peak < .1
        assert min(d) > .03 and max(e) < 1e-6
        detail = f"depth {depth:.6f} pass {max(d):.6f} joint {max(e):.3g}"
    else:
        # A negative gap alone is overlap. Crossing requires the center
        # to move beyond the wall center, 0.11 m past first touch.
        crossings = sum(min(a[i:i+8]) < -.11 for i in range(0, ROWS, 8))
        through = sum(min(a[i:i+8]) < -.22 for i in range(0, ROWS, 8))
        assert max(map(abs, d)) < .00001 and peak <= 20001
        if scene == 2:
            assert through > 180
        else:
            assert count > 1400 and through == 0 and max(energy[1::8]) < 2
            if scene == 3:
                assert crossings == 0 and min(a) > -.08
            if scene == 6:
                assert crossings == 0 and min(a) > -.025 and peak < .1
        detail = (f"center {crossings} through {through} gap {min(a):.6f} "
                  f"manifold {min(b):.6f} events {sum(e):.0f}")
    print(f"{NAMES[scene]:8s} variable={varying} outer={steps if scene!=6 and scene<9 else 'auto'} "
          f"contacts {count} peak J/kg {peak:.6f} {detail}")
    return values


def compare_arrivals(case, values, budgets):
    scene, varying, _ = case
    if scene < 9:
        return
    if scene%2:
        budgets[varying] = values
        return
    base = budgets.pop(varying)
    delta = max(math.hypot(values[k]-base[k], values[k+1]-base[k+1])
                for k in range(0, SIZE, WIDTH))
    changes = sum((a > 0) != (b > 0) for a,b in zip(values[7::WIDTH], base[7::WIDTH]))
    assert sum(values[10::WIDTH]) < sum(base[10::WIDTH])*.25
    assert min(min(values[8::WIDTH]), min(values[9::WIDTH])) > min(base[8::WIDTH])
    print(f"Peak XY trajectory difference {delta:.6f} m, {changes} changed contact ticks")


def entry(lib):
    fn = lib.endurance
    fn.argtypes = [c.c_uint32]*3 + [c.c_void_p, c.c_size_t]
    fn.restype = c.c_uint32
    return fn


def native():
    fn = entry(c.CDLL(str(Path(__file__).with_name("motion.so").resolve())))

    def run(case):
        row = (c.c_float*SIZE)()
        assert fn(*case, row, SIZE) == 1
        return bytes(row)

    budgets = {}
    for case in scenarios():
        data = run(case)
        start = time.perf_counter()
        assert data == run(case), case
        if case[0] >= 9:
            print(f"native {(time.perf_counter()-start)*1000:.2f} ms", end=" ")
        compare_arrivals(case, inspect(case, data), budgets)


def browser_replay(page, lib):
    fn = entry(lib)
    identical = 0
    page.evaluate("""async size => {
        async function load(path, env = {}) {
            const {instance} = await WebAssembly.instantiate(await (await fetch(path)).arrayBuffer(), {env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app = await load('motion.wasm', await load('solver.wasm'))
        const ptr = app.blood_alloc(size*4,16)
        window.replay = args => {
            const start = performance.now()
            if (!ptr || app.endurance(...args,ptr,size)!==1) throw Error('trace failed')
            window.elapsed = performance.now()-start
            const bytes = new Uint8Array(app.memory.buffer,ptr,size*4)
            let text = ''
            for(let i=0;i<bytes.length;i+=8192) text+=String.fromCharCode(...bytes.subarray(i,i+8192))
            return btoa(text)
        }
    }""", SIZE)
    budgets = {}
    for case in scenarios():
        data = page.evaluate("args => replay(args)", case)
        assert data == page.evaluate("args => replay(args)", case), case
        raw = base64.b64decode(data)
        if case[0] >= 9:
            print(f"browser {page.evaluate('window.elapsed'):.2f} ms", end=" ")
        web = inspect(case, raw)
        compare_arrivals(case, web, budgets)
        row = (c.c_float*SIZE)()
        assert fn(*case, row, SIZE) == 1
        if bytes(row) == raw:
            identical += 1
        else:
            print("Cross-target max absolute errors by column", case,
                  [max(abs(row[i]-web[i]) for i in range(j,SIZE,WIDTH)) for j in range(WIDTH)])
    print("Endurance replay passed", ROWS*len(list(scenarios())), "ticks per run,",
          identical, "cases bit-identical across targets")


if __name__ == "__main__":
    native()
