// Small helpers for a page that calls the navigation WebAssembly module. Copy what you need.
// A mesh is a BigInt. A point is three floats. Lists cross the border as address and count.
export async function open(url) {
  const { instance } = await WebAssembly.instantiate(await (await fetch(url)).arrayBuffer(), {});
  const api = instance.exports;
  api.__wasm_call_ctors?.();
  const alloc = bytes => {
    const at = api.blood_alloc(bytes, 16) >>> 0;
    if (!at) throw Error("No WebAssembly memory");
    return at;
  };
  // Memory can grow in any call, so make a new view each time.
  const floats = (at, count) => new Float32Array(api.memory.buffer, at, count);
  const words = (at, count) => new Uint32Array(api.memory.buffer, at, count);

  // Lend bytes to one call.
  function lend(bytes, use) {
    const at = alloc(Math.max(1, bytes.byteLength));
    try {
      new Uint8Array(api.memory.buffer, at, bytes.byteLength)
        .set(new Uint8Array(bytes.buffer, bytes.byteOffset, bytes.byteLength));
      return use(at);
    } finally { api.blood_free(at, Math.max(1, bytes.byteLength)); }
  }
  const boxes = list => new Float32Array(list.flat());
  const tiles = list => new Uint32Array(list.flat());
  return {
    api, alloc, floats, words,
    restore: recipe => lend(recipe, at => api.bs_web_nav_restore(at, recipe.length)),
    restoreTiles: (recipe, cells, changes) => lend(recipe, at => lend(tiles(cells), list =>
      api.bs_web_nav_restore_tiles(at, recipe.length, list, cells.length, changes))),
    stream: (key, cells, changes) => lend(tiles(cells), list =>
      api.bs_web_nav_stream(key, list, cells.length, changes)),
    obstacles: (key, list, budget = 64, selective = false) => lend(boxes(list), at =>
      api.bs_web_nav_obstacles(key, at, list.length, budget, Number(selective))),
    heights: (key, recipe, budget = 64, selective = false) => lend(recipe, at =>
      api.bs_web_nav_heights(key, at, recipe.length, budget, Number(selective))),
    areas: (key, ids) => lend(new Uint32Array(ids), at => api.bs_web_nav_areas(key, at, ids.length)),
    snapshot(key) {
      const size = api.bs_web_nav_snapshot(key, 16, 0) >>> 0;
      if (!size) return null;
      const at = alloc(size);
      try {
        api.bs_web_nav_snapshot(key, at, size);
        return new Uint8Array(api.memory.buffer, at, size).slice();
      } finally { api.blood_free(at, size); }
    },
  };
}
