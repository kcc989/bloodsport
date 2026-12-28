"""Optional fine-step rotational replay. See ENDURANCE.md for model and cost."""
import base64
from collections import Counter
import ctypes
import math
import struct
import time

SIZE = 32768
LABELS = {13: "budget", 14: "split", 15: "CCD-off", 16: "bounded",
          17: "fine", 18: "finer", 19: "retry"}


def decode(data):
    f = struct.unpack(f"<{SIZE}f", data)
    assert all(map(math.isfinite, f))
    return [f[12*i:12*i+12]+f[24576+4*i:24580+4*i] for i in range(2048)]


def quantiles(values):
    ordered = sorted(values)
    return tuple(ordered[i] for i in (127, 243, 255))


def diagnostics(rows):
    # Independent scalar crossing for this known planar, constant-speed launch.
    # g' < 0 through the tick: normal speed > 197 m/s, rotational term < 3 m/s.
    timing, momentum, slip = [], [], []
    for k in range(0, 2048, 8):
        r = rows[k]
        dt = (1/120, 1/40, 1/100, 7/300)[(k//8)%4]
        a, x = rows[k-1][13:15] if k else (0, 0)
        da, dx = r[13]-a, r[14]-x
        low, high = 0., 1.
        for _ in range(40):
            t = (low+high)/2
            gap = (x+1+t*(dx-200*dt))*math.cos(a+t*da)-.11
            if gap > 0:
                low = t
            else:
                high = t
        if r[2]:
            timing.append(abs(r[2]-high)*dt*1e6)
        # Tangent impulse about a fixed contact point on a solid sphere:
        # delta(v_t) = (I/mr)*delta(omega) = 0.04*delta(omega).
        # This residual also includes motion of the face after impact.
        angle = a+high*da
        momentum.append(abs(-(r[3]-200)*math.sin(angle)+r[4]*math.cos(angle)-.04*r[12]))
        slip.append(abs(-(r[3]-dx/dt)*math.sin(r[13])+r[4]*math.cos(r[13])+.1*r[12]+.01*da/dt))
    return max(timing, default=0), quantiles(momentum), quantiles(slip)


def report(traces):
    ref = traces[18]
    errors = {}
    for scene, rows in traces.items():
        ends = [math.dist(p[:2], q[:2]) for p, q in zip(rows[7::8], ref[7::8])]
        errors[scene] = quantiles(ends)
        dt, momentum, slip = diagnostics(rows)
        energy = max(r[6]+.002*r[12]**2 for r in rows)
        depth = -min(min(r[8], r[9]) for r in rows)
        assert 0 <= depth < .025 and energy < 400 and dt < 1.1
        print(LABELS[scene], "steps", sum(int(r[10]) for r in rows),
              "casts", Counter(int(r[15]) for r in rows[::8]),
              "endpoint errors", tuple(round(e, 5) for e in errors[scene]),
              f"peak depth {depth:.6f} energy {energy:.3f} TOI us {dt:.4f}",
              f"p95 tangent residual {momentum[1]:.4f} slip {slip[1]:.4f}")
    # Same path, no retry versus two prefixes. Never promote a failed cast.
    base, retry = traces[14], traces[19]
    assert sum(r[15] == -3 for r in base[::8]) > 0
    assert all(r[15] in (1, 2, 3) for r in retry[::8])
    for a, b in zip(base[::8], retry[::8]):
        assert (a[15] == 1 and b[15] == 1 and a[2] == b[2]) or (a[15] == -3 and b[15] > 1)
    assert errors[14][1] > .7 and max(errors[i][1] for i in (15, 16, 19)) < .35
    assert errors[19][0] < .05 and min(r[8] for r in retry) > -.004
    assert sum(r[10] for r in retry) < sum(r[10] for r in traces[13])*.3
    # Launch 233 uses fallback. Through its first dense step the two
    # schedules are identical, then scene 15 switches off CCD.
    assert base[1864][15] == -3
    assert base[1871][1] < 1.3 and traces[15][1871][1] > 2.3 and ref[1871][1] > 2.3


def audit(page, lib):
    fn = lib.rotation_audit
    fn.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_size_t]
    fn.restype = ctypes.c_uint32
    page.evaluate("""async size => {
        async function load(name, env={}) {
            const {instance} = await WebAssembly.instantiate(await (await fetch(name+'.wasm')).arrayBuffer(), {env})
            instance.exports.__wasm_call_ctors?.()
            return instance.exports
        }
        const app = await load('motion', await load('solver'))
        const ptr = app.blood_alloc(size*4,16)
        window.rotation = scene => {
            const start = performance.now()
            if (!ptr || app.rotation_audit(scene,ptr,size)!==1) throw Error('rotation failed')
            const ms = performance.now()-start
            const bytes = new Uint8Array(app.memory.buffer,ptr,size*4)
            let text = ''
            for(let i=0;i<bytes.length;i+=8192) text+=String.fromCharCode(...bytes.subarray(i,i+8192))
            return [ms,btoa(text)]
        }
    }""", SIZE)
    native, browser = {}, {}
    for scene in LABELS:
        buf = (ctypes.c_float*SIZE)()
        start = time.perf_counter()
        assert fn(scene, buf, SIZE) == 1
        elapsed = (time.perf_counter()-start)*1000
        ms, data = page.evaluate("scene => rotation(scene)", scene)
        raw = base64.b64decode(data)
        native[scene], browser[scene] = decode(bytes(buf)), decode(raw)
        print(f"{LABELS[scene]} Linux {elapsed:.1f} ms Chromium {ms:.1f} ms equal {bytes(buf)==raw}")
    report(native)
    report(browser)
