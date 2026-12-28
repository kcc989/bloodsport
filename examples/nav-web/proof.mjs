import { init } from "recast-navigation";
import { generateSoloNavMesh } from "@recast-navigation/generators";
import { navigationHost } from "./host.mjs";

function check(ok, message) {
  if (!ok) throw new Error(message);
}

export async function test() {
  await init();
  const host = navigationHost(() => api.memory);
  const { instance } = await WebAssembly.instantiateStreaming(fetch("./nav.wasm"), { env: host.imports });
  const api = instance.exports;
  api.__wasm_call_ctors?.();
  const input = api.blood_alloc(24, 16) >>> 0;
  const out = api.blood_alloc(384, 16) >>> 0;
  check(input && out, "Blood allocation");
  try {
    // Authored U and disconnected island. One world unit is four Recast cells.
    const vertices = [], triangles = [];
    function rect(x, z, x2, z2) {
      const i = vertices.length / 3;
      vertices.push(x,0,z, x,0,z2, x2,0,z2, x2,0,z);
      triangles.push(i,i+1,i+2, i,i+2,i+3);
    }
    rect(0,0,4,6);
    rect(8,0,12,6);
    rect(0,6,12,10);
    rect(16,0,20,4);
    const build = () => {
      const baked = generateSoloNavMesh(vertices, triangles, {
        cs: 0.25, ch: 0.125, walkableRadius: 1, walkableHeight: 4,
        walkableClimb: 1, minRegionArea: 0, mergeRegionArea: 0, maxSimplificationError: 0.1,
      });
      check(baked.success, baked.error);
      return host.adopt(baked.navMesh);
    };
    const key = build();
    const endpoints = [2,0,2, 10,0,2];
    function search(id, points, exclude = 0, capacity = 96) {
      new Float32Array(api.memory.buffer, input, 6).set(points);
      return api.bs_web_nav_query(id, 1, exclude, 1, input, points.length, out, capacity);
    }
    check(search(key, [2,0,2]) === 1, "nearest");
    check(new Float32Array(api.memory.buffer, out, 3).join() === "2,0.125,2", "projection");
    check(search(key, endpoints, 1) === 0, "excluded");
    check(search(key, [2,0,2, 18,0,2]) === 0, "partial route");
    check(search(key, [2,NaN,2]) === -1, "invalid point");
    check(search(key, endpoints, 0, 3) === -2, "short output");
    check(new Float32Array(api.memory.buffer, out, 3).join() === "2,0.125,2", "failure mutated output");
    const begin = performance.now();
    const expected = [2,0.125,2, 3.5,0.125,6, 4,0.125,6.5,
                      8,0.125,6.5, 8.5,0.125,6, 10,0.125,2];
    const count = expected.length / 3;
    for (let i = 0; i < 1000; ++i) {
      check(search(key, endpoints) === count, "corner count");
      const actual = new Float32Array(api.memory.buffer, out, expected.length);
      check(expected.every((v, j) => actual[j] === v), "corner location");
    }
    const meanUs = performance.now() - begin;
    const corners = [...new Float32Array(api.memory.buffer, out, count * 3)];
    check(api.bs_web_nav_close(key) === 1, "release");
    const second = build();
    check(api.bs_web_nav_close(key) === 0 && search(key, endpoints) === -4, "stale");
    check(search(second, endpoints) === count, "replacement");
    return { meanUs, corners };
  } finally {
    host.closeAll();
    api.blood_free(input, 24);
    api.blood_free(out, 384);
  }
}
