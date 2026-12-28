import { init } from "recast-navigation";
import { navigationHost } from "./host.mjs";
import { recipeCache } from "./recipe.mjs";

async function load(file, env = {}) {
  const { instance } = await WebAssembly.instantiateStreaming(fetch(file), { env });
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}

export async function run(bytes, manifest) {
  await init();
  const solver = await load("solver.wasm");
  const host = navigationHost(() => app.memory);
  const live = new Set();
  const app = await load("regions.wasm", {
    ...solver, ...host.imports,
    bs_web_nav_release(key) {
      if (!live.delete(key)) throw Error("unexpected retirement");
      return host.imports.bs_web_nav_release(key);
    },
    region_load(ptr, len, cell, budget) {
      const data = new Uint8Array(app.memory.buffer, ptr, len);
      try {
        const key = recipeCache().stream(host, 0, data, [[0, 0], [cell, 0]], budget);
        if (key) live.add(key);
        return key;
      } catch (error) {
        if (error instanceof RangeError && budget < 2) return 0;
        throw error;
      }
    }
  });
  const arrivals = new Map();
  for (const i of [2, 1, 0, 4, 3]) {
    const file = await fetch(i + ".bsc");
    if (!file.ok) throw Error("missing chunk");
    const data = new Uint8Array(await file.arrayBuffer());
    if (data.length !== 140) throw Error("chunk size");
    arrivals.set(i, data);
  }
  const p = app.blood_alloc(700, 16), q = app.blood_alloc(256, 16);
  const crc = app.blood_alloc(20, 16);
  function measure(call) {
    const start = performance.now();
    const id = call();
    const ready = performance.now();
    if (!id || live.size) throw Error("window or mesh lifetime");
    const ok = app.region_steps(id);
    const end = performance.now();
    if (!app.region_close(id) || !ok || app.region_steps(id)) throw Error("world lifetime");
    return [Array.from(new Float32Array(app.memory.buffer, q, 64)), ready-start, end-ready];
  }
  if (!p || !q || !crc || bytes.length > 700) throw Error("allocation");
  try {
    new Uint8Array(app.memory.buffer, p, bytes.length).set(bytes);
    const original = measure(() => app.region_run(p, bytes.length, q, 64));
    new Uint32Array(app.memory.buffer, crc, 5).set(manifest);
    for (const [i, data] of arrivals) new Uint8Array(app.memory.buffer, p + 140*i, 140).set(data);
    if (app.region_chunks(crc, 5, p, 699, q, 64)) throw Error("short payload");
    return [original, measure(() => app.region_chunks(crc, 5, p, 700, q, 64))];
  } finally {
    host.closeAll();
    app.blood_free(p, 700);
    app.blood_free(crc, 20);
    app.blood_free(q, 256);
  }
}
