"""Native and browser acceptance checks for the three-link load fixture."""
import base64
import ctypes as c
import math
from pathlib import Path
import struct
import sys


def cases():
    for mass in (1, 8):
        for hz in (30, 60, 120):
            for iterations in (4, 12):
                yield hz, iterations, mass, 0
    yield 60, 4, 8, 2


def inspect(args, data):
    hz, iterations, mass, threshold = args
    f = struct.unpack(f"<{128*hz}f", data)
    assert all(map(math.isfinite, f))
    columns = [f[j::16] for j in range(16)]
    peak = [max(map(abs, col)) for col in columns]
    for i, cap in enumerate([80, 18, 18]):
        assert peak[3+i]*hz*iterations <= cap+.001
    assert abs(peak[3]*hz*iterations-80) < .001
    assert all(i >= 0 for i in columns[10])
    # A step of 1/120 s is too long for the hit on the stop: the anchor opens for a moment.
    assert peak[9] > 0 and (peak[10] > 0 or threshold) and peak[11] < (.3 if hz*iterations == 120 else .12)
    violation = max(peak[0]-.7, peak[1]-.55, peak[2]-.55, 0)
    assert violation < .28 and max(peak[6:9]) > 0
    if threshold:
        first = next(i for i,v in enumerate(columns[9]) if v >= threshold)
        assert columns[15] == (1.,)*(first+1)+(0.,)*(8*hz-first-1)
        assert first == 74 and all(v == 0 for v in columns[9][first+1:])
        print("Caller detached after tick", first, "at", columns[9][first], "N s")
    else:
        assert min(columns[15]) == 1 and 50 < max(columns[12]) < 170
        print(f"{mass} kg {hz} Hz {iterations} iterations: anchor {peak[11]:.5f} m "
              f"limit overshoot {violation:.5f} rad energy {max(columns[12]):.3f} J "
              f"stop cache {peak[10]:.4f} N s")
    return sum(columns[11]) / len(columns[11]), violation


def check(samples):
    coarse = {}
    for args, raw in samples:
        hz, iterations, mass, threshold = args
        error = inspect(args, raw)
        if threshold:
            continue
        if iterations == 4:
            coarse[hz, mass] = error
        else:
            anchor, angle = coarse[hz, mass]
            assert error[0] < anchor and error[1] < angle + .001


def native(lib):
    fn = c.CDLL(str(Path(lib).resolve())).load_trace
    fn.argtypes = [c.c_uint32, c.c_uint32, c.c_float, c.c_float, c.c_void_p, c.c_size_t]
    fn.restype = c.c_uint32
    assert fn(60, 4, 1, 0, None, 0) == 0
    for args in cases():
        n = 128*args[0]
        row = (c.c_float*n)()
        assert fn(*args, row, n) == 8*args[0]
        raw = bytes(row)
        assert fn(*args, row, n) == 8*args[0] and bytes(row) == raw
        yield args, raw


def browser(page, reference):
    page.evaluate("""async () => {
        async function load(name,env={}) {
            const {instance} = await WebAssembly.instantiate(await (await fetch(name+'.wasm')).arrayBuffer(),{env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app=await load('drop')
        const ptr=app.blood_alloc(128*120*4,16)
        window.loadTrace=args=>{
            const n=args[0]*128
            if(!ptr || app.load_trace(...args,ptr,n)!==args[0]*8) throw Error('load trace failed')
            const bytes=new Uint8Array(app.memory.buffer,ptr,n*4)
            let text=''
            for(let i=0;i<bytes.length;i+=8192)text+=String.fromCharCode(...bytes.subarray(i,i+8192))
            return btoa(text)
        }
    }""")
    out = []
    for args in cases():
        raw = page.evaluate("args=>loadTrace(args)", args)
        assert raw == page.evaluate("args=>loadTrace(args)", args)
        out.append((args, base64.b64decode(raw)))
    check(out)
    native_rows = list(struct.iter_unpack("<16f", reference.read_bytes()))
    web_rows = list(struct.iter_unpack("<16f", b"".join(data for _,data in out)))
    assert len(native_rows) == len(web_rows)
    peak = 0
    for native_row, web_row in zip(native_rows, web_rows):
        assert native_row[3:] == web_row[3:]
        peak = max(peak, *(abs(native_row[i]-web_row[i]) for i in range(3)))
    assert peak <= 1e-7
    print(len(web_rows), "articulated ticks, maximum native/browser angle difference", peak)


if __name__ == "__main__":
    traces = list(native(sys.argv[1]))
    check(traces)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_bytes(b"".join(raw for _,raw in traces))
