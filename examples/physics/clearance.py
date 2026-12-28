"""Measure full consumer calls, including creation and 32 clearance passes."""
import ctypes as c
from pathlib import Path
from statistics import median
import sys
from time import perf_counter


def native(lib):
    check = c.CDLL(str(Path(lib).resolve())).clearance_check
    check.argtypes = [c.c_uint32, c.c_uint32]
    check.restype = c.c_uint32
    assert check(0, 0) == 1 and check(4097, 0) == 0 and check(1, 2) == 0
    for n in (50, 500):
        samples = [[], []]
        for i in range(12):
            for mode in (i % 2, 1 - i % 2):
                start = perf_counter()
                assert check(n, mode) == 1
                if i >= 2:
                    samples[mode].append((perf_counter()-start)*1000)
        print("Clearance native", n, "x 32 median ms (scalar, batch)", list(map(median, samples)))


def browser(page):
    results = page.evaluate("""async () => {
        async function load(name,env={}) {
            const {instance} = await WebAssembly.instantiate(await (await fetch(name+'.wasm')).arrayBuffer(),{env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app=await load('drop',await load('solver'))
        if(app.clearance_check(0,0)!==1) throw Error('moving clearance replay failed')
        return [50,500].map(n=>{
            const samples=[[],[]]
            for(let i=0;i<12;i++) for(const mode of [i%2,1-i%2]){
                const start=performance.now()
                if(app.clearance_check(n,mode)!==1) throw Error('crowd clearance mismatch')
                if(i>=2) samples[mode].push(performance.now()-start)
            }
            return [n,samples]
        })
    }""")
    for n, samples in results:
        print("Clearance browser", n, "x 32 median ms (scalar, batch)", list(map(median, samples)))


if __name__ == "__main__":
    native(sys.argv[1])
