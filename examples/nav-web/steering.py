"""Compare each native and Chromium Blood step on identical caller-owned data."""
import ctypes as c
import crossing
from math import hypot
from pathlib import Path
import shutil
from time import perf_counter_ns
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[2]
target = root / "target"
native = c.CDLL(str(target / "steering.so"))
step = native.bs_disc_step
step.argtypes = [c.POINTER(c.c_float), c.c_size_t]
step.restype = c.c_bool
native.bs_disc_routes.argtypes = step.argtypes
native.bs_disc_routes.restype = step.restype

# Four pairs of discs on opposing straight paths. XZ position, current and
# desired velocities, radius. No native object pointer crosses the ABI.
initial = [v for lane in range(4) for sign in (1, -1)
           for v in (-2*sign, lane*4, sign, 0, 0, 0, 0.35)]
actors = (c.c_float * len(initial))(*initial)
start = perf_counter_ns()
assert native.bs_disc_routes(actors, 8)
print("Four-tile bake and eight routes ns", perf_counter_ns()-start)
initial = list(actors)
history = []
elapsed = 0
for _ in range(100):
    start = perf_counter_ns()
    assert step(actors, 8)
    elapsed += perf_counter_ns() - start
    history.append(list(actors))
    for i in range(0, len(actors), 7):
        assert hypot(*actors[i+2:i+4]) <= 1.00001
        for j in range(i+7, len(actors), 7):
            assert hypot(actors[i]-actors[j], actors[i+1]-actors[j+1]) >= 0.69999
assert all(actors[i] * actors[i+4] > 1 for i in range(0, len(actors), 7))

cross_native = crossing.run(native)

with sync_playwright() as runner:
    browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    trace, ms, congestion = page.evaluate("""async ([code, kernel, app, initial]) => {
        const url = URL.createObjectURL(new Blob([code], { type: "text/javascript" }));
        const { steeringHost } = await import(url);
        URL.revokeObjectURL(url);
        const host = await steeringHost(new Uint8Array(kernel), () => api.memory);
        const { instance } = await WebAssembly.instantiate(new Uint8Array(app), { env: host.imports });
        const api = instance.exports;
        api.__wasm_call_ctors?.();
        const bytes = initial.length * 4;
        const ptr = api.blood_alloc(bytes, 16) >>> 0;
        if (!ptr) throw Error("Blood allocation");
        try {
            const view = () => new Float32Array(api.memory.buffer, ptr, initial.length);
            view().set(initial);
            const trace = [];
            const start = performance.now();
            for (let i = 0; i < 100; ++i) {
                if (!api.bs_disc_step(ptr, 8)) throw Error("step failed");
                trace.push([...view()]);
            }
            const elapsed = performance.now() - start;
            const congestion = [];
            const length = 480*33;
            const buffer = api.blood_alloc(4*length, 16);
            if (!buffer) throw Error("trace allocation");
            try {
                for (const mode of [0,1]) {
                    const t = performance.now();
                    if (!api.bs_cross(buffer, length, mode)) throw Error("crossing");
                    const ns = (performance.now()-t)*1e6/480;
                    congestion.push([ns, [...new Float32Array(api.memory.buffer, buffer, length)]]);
                }
            } finally {
                api.blood_free(buffer, 4*length);
            }
            if (!host.close() || host.close() || api.bs_disc_step(ptr, 8)) throw Error("stale kernel");
            if (view().some((v, i) => v !== trace[99][i])) throw Error("partial write");
            return [trace, elapsed, congestion];
        } finally {
            host.close();
            api.blood_free(ptr, bytes);
        }
    }""", [(root / "backends/nav-web/steering.mjs").read_text(),
           list((target / "avoid.wasm").read_bytes()),
           list((target / "group.wasm").read_bytes()), initial])
    browser.close()
error = max(abs(a-b) for row, actual in zip(history, trace, strict=True)
            for a, b in zip(row, actual, strict=True))
print("8 discs, mean native ns", elapsed/100, "browser ns including copy", ms*10000,
      "maximum absolute difference", error)
assert error < 0.0001

for response, (ns, samples) in enumerate(congestion):
    print("response", response, "Chromium mean step ns", ns)
    crossing.check(samples, response)
    delta = max(abs(x-y) for i,(x,y) in enumerate(zip(cross_native[response], samples, strict=True)) if i%33 != 32)
    print("max coordinate difference", delta)
    assert delta < 0.0001
