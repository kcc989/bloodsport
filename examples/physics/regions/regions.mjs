import { init, Raw } from "recast-navigation";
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
  let results;
  try {
    new Uint8Array(app.memory.buffer, p, bytes.length).set(bytes);
    const original = measure(() => app.region_run(p, bytes.length, q, 64));
    new Uint32Array(app.memory.buffer, crc, 5).set(manifest);
    for (const [i, data] of arrivals) new Uint8Array(app.memory.buffer, p + 140*i, 140).set(data);
    if (app.region_chunks(crc, 5, p, 699, q, 64)) throw Error("short payload");
    results = [original, measure(() => app.region_chunks(crc, 5, p, 700, q, 64))];
  } finally {
    host.closeAll();
    app.blood_free(p, 700);
    app.blood_free(crc, 20);
    app.blood_free(q, 256);
  }
  installDelivery(app, solver, live, bytes, manifest);
  return results;
}

// Playwright holds each second response until the driver releases it.
// Only this main-thread dispatcher touches the session or solver.
function installDelivery(app, solver, live, bytes, manifest) {
  const size = app.region_size();
  const state = app.blood_alloc(size, 16), p = app.blood_alloc(512, 16), crc = app.blood_alloc(12, 16);
  if (!state || !p || !crc || bytes.length > 512) throw Error("session allocation");
  new Uint8Array(app.memory.buffer, state, size).fill(0);
  new Uint8Array(app.memory.buffer, p, bytes.length).set(bytes);
  new Uint32Array(app.memory.buffer, crc, 3).set(manifest.slice(0, 3));
  if (!app.region_open(state, 1, p, bytes.length)) throw Error("session open");
  const jobs = new Map();
  let length = 0;
  async function read(name) {
    const result = await fetch(name, {cache: "no-store"});
    if (!result.ok) throw Error("chunk fetch");
    return new Uint8Array(await result.arrayBuffer());
  }
  window.delivery = async (name, id, cell) => {
    if (name === "start") {
      jobs.set(id, Promise.all([read("0.bsc"), read(cell+".bsc?hold="+id)]));
    } else if (name === "complete") {
      const [first, second] = await jobs.get(id);
      jobs.delete(id);
      length = first.length + second.length;
      if (length > 512) throw Error("delivery overflow");
      const data = new Uint8Array(app.memory.buffer, p, length);
      data.set(first);
      data.set(second, first.length);
    } else if (name === "finish") {
      return app.region_finish(state, 1, id, crc, 3, p, length);
    } else if (name === "sample") {
      if (!app.region_sample(state, 1, p, 12)) return [];
      if (live.size !== 1 || jobs.size > 2) throw Error("resident resources");
      return Array.from(new Uint32Array(app.memory.buffer, p, 12));
    } else if (name === "free" || name === "again") {
      if (jobs.size || live.size) throw Error("undrained session");
      app.blood_free(state, size);
      app.blood_free(p, 512);
      app.blood_free(crc, 12);
      delete window.delivery;
      const capacity = {
        blood: app.memory.buffer.byteLength,
        rapier: solver.memory.buffer.byteLength,
        recast: Raw.Module.HEAPU8.buffer.byteLength,
      };
      if (name === "again") installDelivery(app, solver, live, bytes, manifest);
      return capacity;
    } else {
      return app["region_"+name](state, 1, id);
    }
  };
}
