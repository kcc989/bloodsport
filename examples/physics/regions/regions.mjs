import { init } from "recast-navigation";
import { navigationHost } from "./host.mjs";
import { recipeCache } from "./recipe.mjs";

async function load(file, env = {}) {
  const { instance } = await WebAssembly.instantiateStreaming(fetch(file), { env });
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}

export async function run(bytes) {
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
  const p = app.blood_alloc(bytes.length, 16), q = app.blood_alloc(256, 16);
  if (!p || !q) throw Error("allocation");
  try {
    new Uint8Array(app.memory.buffer, p, bytes.length).set(bytes);
    const start = performance.now();
    const id = app.region_run(p, bytes.length, q, 64);
    const ready = performance.now();
    if (!id || live.size) throw Error("window or mesh lifetime");
    const ok = app.region_steps(id);
    const end = performance.now();
    if (!app.region_close(id) || !ok || app.region_steps(id)) throw Error("world lifetime");
    return [Array.from(new Float32Array(app.memory.buffer, q, 64)), ready-start, end-ready];
  } finally {
    host.closeAll();
    app.blood_free(p, bytes.length);
    app.blood_free(q, 256);
  }
}
