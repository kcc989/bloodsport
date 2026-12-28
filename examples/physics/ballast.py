"""Compare in-place mass changes with rebuilding an offset collider."""
import ctypes as c
import math
from pathlib import Path
from statistics import median
import sys
from time import perf_counter


def check(rows):
    assert len(rows) == 4
    for count, updated, rebuilt in [(1, *rows[:2]), (256, *rows[2:])]:
        assert len(updated) == len(rebuilt) == 12
        assert all(math.isfinite(v) for v in updated + rebuilt)
        assert math.dist(updated, rebuilt) < 1e-5
        expected = [.1, 1, .5, 8, 1.5, 1.6, 1, 1.5]
        if count == 1:
            expected.extend([6, 8, 1.6+1/120, 1/120])
        else:
            expected.extend([1, 3])
        assert math.dist(updated[:len(expected)], expected) < 1e-5


def native(lib, base):
    app = c.CDLL(str(Path(lib).resolve()))
    if base:
        for scenario in range(3):
            assert app.shape_check(scenario) == 1, scenario
    fn = app.ballast_run
    fn.argtypes = [c.c_uint32, c.c_uint32, c.c_void_p, c.c_size_t]
    fn.restype = c.c_uint32
    buf = (c.c_float*12)()
    assert not fn(0, 4097, buf, 12) and not fn(1, 1, buf, 11)

    def run(mode, count):
        assert fn(base+mode, count, buf, 12) == count
        return list(buf)

    rows = [run(mode, count) for count in (1, 256) for mode in (0, 1)]
    check(rows)
    samples = [[], []]
    for i in range(14):
        for mode in (i % 2, 1 - i % 2):
            start = perf_counter()
            data = run(mode, 256)
            elapsed = (perf_counter()-start)*1000
            assert data == rows[2+mode]
            if i >= 2:
                samples[mode].append(elapsed)
    print("Geometry" if base else "Mass", "native 256 updates + steps median ms (in place, rebuilt)", list(map(median, samples)))
    return rows


def compare(page, lib, base):
    reference = native(lib, base)
    rows, samples = page.evaluate("""async base => {
        async function load(name,env={}) {
            const {instance} = await WebAssembly.instantiate(await (await fetch(name+'.wasm')).arrayBuffer(),{env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app=await load('drop',await load('solver')), ptr=app.blood_alloc(48,16)
        if(base) for(const scenario of [0,1,2]){
            if(app.shape_check(scenario)!==1) throw Error('shape check '+scenario)
        }
        function run(mode,count) {
            if(!ptr || app.ballast_run(base+mode,count,ptr,12)!==count) throw Error('ballast failed')
            return Array.from(new Float32Array(app.memory.buffer,ptr,12))
        }
        const rows=[run(0,1), run(1,1), run(0,256), run(1,256)], samples=[[],[]]
        for(let i=0;i<14;i++) for(const mode of [i%2,1-i%2]) {
            const start=performance.now(), data=run(mode,256), elapsed=performance.now()-start
            if(data.some((v,j)=>v!==rows[2+mode][j])) throw Error('ballast replay mismatch')
            if(i>=2) samples[mode].push(elapsed)
        }
        return [rows,samples]
    }""", base)
    check(rows)
    assert all(math.dist(a,b) < 1e-5 for a,b in zip(reference,rows))
    print("Geometry" if base else "Mass", "browser 256 updates + steps median ms (in place, rebuilt)", list(map(median, samples)))


def browser(page, lib):
    for base in (0, 2):
        compare(page, lib, base)


if __name__ == "__main__":
    for base in (0, 2):
        native(sys.argv[1], base)
