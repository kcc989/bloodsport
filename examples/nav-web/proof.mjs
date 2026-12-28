import { init, importNavMesh } from "recast-navigation";
import { generateSoloNavMesh, generateTiledNavMesh } from "@recast-navigation/generators";
import { navigationHost } from "./host.mjs";

function check(ok, message) {
  if (!ok) throw new Error(message);
}

export async function test(recipes = [],reference = [],profiles = [], window = []) {
  await init();
  const host = navigationHost(() => api.memory);
  const { instance } = await WebAssembly.instantiateStreaming(fetch("./nav.wasm"), { env: host.imports });
  const api = instance.exports;
  api.__wasm_call_ctors?.();
  const input = api.blood_alloc(24, 16) >>> 0;
  const out = api.blood_alloc(384, 16) >>> 0;
  check(input && out, "Blood allocation");
  try {
    const streaming=window.length ? await windows(host,api,input,out,recipes,window) : null;
    if (profiles.length) await verifySlopes(host,api,recipes,profiles);
    if (reference.length) await verifyLines(host,api,recipes,reference);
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
    return { meanUs, corners, streaming, local: await localized(host, api, search, input, out), tiled: await tiled(host, api, input, out, recipes) };
  } finally {
    host.closeAll();
    api.blood_free(input, 24);
    api.blood_free(out, 384);
  }
}

// Same triangles, voxel dimensions and route as the native nav_demo.
async function tiled(host, api, input, out, recipes) {
  const vertices = [0,0,0, 0,0,4, 14,0,4, 14,0,0, 18,0,0, 18,0,4, 24,0,4, 24,0,0];
  const indices = [0,1,2, 0,2,3, 4,5,6, 4,6,7];
  function build(bidirectional, blocked = false) {
    // Omit the crossing between x=7 and x=9 in a replacement bake.
    const xyz = blocked ? [0,0,0, 0,0,4, 7,0,4, 7,0,0, ...vertices.slice(12),
                           9,0,0, 9,0,4, 14,0,4, 14,0,0] : vertices;
    const faces = blocked ? [...indices, 8,9,10, 8,10,11] : indices;
    const result = generateTiledNavMesh(xyz, faces, {
      cs: 0.25, ch: 0.125, tileSize: 32, walkableRadius: 1,
      walkableHeight: 4, walkableClimb: 1, minRegionArea: 0,
      mergeRegionArea: 0, maxSimplificationError: 0.1,
      offMeshConnections: [{
        startPosition: { x: 13, y: 0.125, z: 2 },
        endPosition: { x: 19, y: 0.125, z: 2 },
        radius: 0.5, flags: 2, userId: 42, bidirectional,
      }],
    });
    check(result.success, result.error);
    const mesh = result.navMesh;
    let populated = 0;
    for (let i = 0; i < mesh.getMaxTiles(); ++i) if (mesh.getTile(i).header()) ++populated;
    check(populated === 3, "tile count " + populated);
    return mesh;
  }
  const ptr = api.blood_alloc(16, 16) >>> 0;
  check(ptr, "marker buffer");
  try {
    const t = performance.now();
    const key = host.adopt(build(false));
    const bakeMs = performance.now() - t;
    function route(id, reverse = false, exclude = 0, limit = 4) {
      const ends = reverse ? [22,0,2, 2,0,2] : [2,0,2, 22,0,2];
      new Float32Array(api.memory.buffer, input, 6).set(ends);
      return api.bs_web_nav_marked_query(id, 65535, exclude, 0.25, input, 6, out, 12, ptr, limit);
    }
    function verify(id, reverse) {
      const n = route(id, reverse);
      check(n === 4, "linked path count " + n);
      const path = new Float32Array(api.memory.buffer, out, 12);
      const marks = new Uint32Array(api.memory.buffer, ptr, 4);
      const xs = reverse ? [22,19,13,2] : [2,13,19,22];
      for (let i = 0; i < n; ++i) {
        check(path[i*3] === xs[i] && path[i*3+1] === 0.125 && path[i*3+2] === 2, "XYZ mismatch");
        check(marks[i] === (i === 1 ? 42 : 0), "marker mismatch");
      }
    }
    new Float32Array(api.memory.buffer, input, 3).set([8,0.125,2]);
    check(api.bs_web_nav_query(key, 1, 0, 0, input, 3, out, 3) === 1, "tile seam");
    new Float32Array(api.memory.buffer, input, 3).set([0.25,0.125,2]);
    check(api.bs_web_nav_query(key, 1, 0, 0.24, input, 3, out, 3) === 0, "outside radius");
    check(api.bs_web_nav_query(key, 1, 0, 0.25, input, 3, out, 3) === 1, "boundary radius");
    check(new Float32Array(api.memory.buffer, out, 3).join() === "0.5,0.125,2", "edge");
    new Uint32Array(api.memory.buffer, ptr, 4).fill(99);
    check(route(key, true) === 0, "one-way");
    check(route(key, false, 2) === 0, "link filter");
    check(route(key, false, 0, 2) === -2, "short markers");
    check(new Uint32Array(api.memory.buffer, ptr, 4).every(id => id === 99), "partial marker write");
    check(new Float32Array(api.memory.buffer, out, 3).join() === "0.5,0.125,2", "partial path write");
    const start = performance.now();
    for (let i = 0; i < 1000; ++i) verify(key, false);
    const meanUs = performance.now() - start;
    const begin = performance.now();
    const saved = host.snapshot(key);
    check(saved instanceof Uint8Array && saved.byteLength > 0, "snapshot");
    const blocked = build(false, true);
    check(!host.replace(key + 2**32, blocked), "invalid key");
    const split = host.replace(key, blocked);
    check(split && route(split) === 0, "closed crossing");
    let rejected = false;
    try { host.replace(split, blocked); } catch { rejected = true; }
    check(rejected && route(split) === 0, "duplicate ownership preserved mesh");
    check(host.snapshot(key) === null && !api.bs_web_nav_close(key), "stale close");
    const original = importNavMesh(saved).navMesh;
    check(!host.replace(key, original), "stale replacement");
    const restored = host.replace(split, original);
    verify(restored, false);
    check(route(restored, true) === 0 && route(split) === -4, "restore direction");
    const replaceMs = performance.now() - begin;
    const two = host.replace(restored, build(true));
    verify(two, true);
    const queue=crossings(api,input,out,two);
    verify(two,true);
    check(route(key) === -4, "stale marked path");
    check(api.bs_web_nav_close(two), "close bidirectional");
    let recipeMs;
    if (recipes.length) {
      const { bakeRecipe, recipeCache } = await import("./recipe.mjs");
      const [open, closed, layered] = recipes.map(r => Uint8Array.from(r));
      const bad = open.slice();
      bad[144] = 99;
      const detached = open.slice();
      new DataView(detached.buffer).setFloat32(192, 16, true);
      for (const invalid of [bad, detached, closed.subarray(1), open.subarray(0, 96)]) {
        let refused = false;
        try { bakeRecipe(invalid).destroy(); } catch (e) { refused = e instanceof RangeError; }
        check(refused, "invalid BSN1 accepted");
      }
      const started = performance.now();
      const cache = recipeCache();
      const source = host.adopt(cache.bake(open));
      check(cache.stats().rasterized === 3, "cold build");
      verify(source, false);
      check(route(source, true) === 0 && route(source, false, 2) === 0, "portable filter");
      const endpoints=new Float32Array(api.memory.buffer,input,6);
      endpoints.set([2,0,2,22,0,2]);
      const pending=api.bs_web_nav_journey_query(source,65535,0,.25,input,6,input,0);
      check(pending>0 && api.bs_web_nav_plan_query(source,65535,0,.25,input,6,input,0)===0,"opt-in links");
      check(api.bs_web_nav_retarget_query(source,pending,65535,0,.25,input,6,input,0)===-6,
            "pending passage cannot be skipped");
      endpoints.set([20,0,2,22,0,2]);
      const local=api.bs_web_nav_plan_query(source,65535,0,.25,input,6,input,0);
      const updated = host.replaceSelective(source, cache.bake(closed),cache);
      check(api.bs_web_nav_carry_query(updated,source,pending)===0,"never transfer passage");
      check(api.bs_web_nav_carry_query(updated,source,local)>0,"disjoint island");
      endpoints.set([2,0,2,22,0,2]);
      check(api.bs_web_nav_ack_query(source,pending,42,.1)===-4,"stale acknowledgement");
      const recover=k=>api.bs_web_nav_recover_query(source,pending,k,65535,0,.25,input,6,input,0);
      check(recover(updated)===0,"blocked recovery");
      check(cache.stats().rasterized === 2, "two seam tiles");
      let failed = false;
      try { cache.bake(detached).destroy(); } catch { failed = true; }
      check(failed && cache.stats().rasterized === 2, "failed bake preserved cache");
      check(route(source) === -4 && route(updated) === 0, "portable blocker");
      const reopened = host.replace(updated, cache.bake(open));
      check(cache.stats().rasterized === 2, "retained link tile");
      endpoints.set([10,0,2,22,0,2]);
      const fresh=recover(reopened);
      check(fresh>0 && api.bs_web_nav_forget_query(reopened,fresh),"recovered displaced actor");
      verify(reopened, false);
      check(api.bs_web_nav_close(reopened), "portable close");
      const timing=layers(host, api, input, out, cache, layered);
      recipeMs = { timing, total: performance.now()-started };

    }
    return { queue, bakeMs, meanUs, replaceMs, bytes: saved.byteLength, recipes: recipes.length, recipeMs };
  } finally {
    api.blood_free(ptr, 16);
  }
}

// Same flat 8 by 8 tile grid and obstacle sequence as nav_demo.updates.
async function localized(host, api, search, input, out) {
  const { bakeRecipe, recipeCache } = await import("./recipe.mjs");
  function fixture(x) {
    const bytes = new Uint8Array(x ? 144 : 120);
    const view = new DataView(bytes.buffer);
    let p = 0;
    function word(v) { view.setUint32(p,v,true); p+=4; }
    function scalar(v) { view.setFloat32(p,v,true); p+=4; }
    [0x314e5342,12,6,0,x ? 1 : 0].forEach(word);
    [0.25,0.125,45].forEach(scalar);
    [32,4,1,1].forEach(word);
    [0,0,0, 0,0,64, 64,0,64, 64,0,0].forEach(scalar);
    [0,1,2,0,2,3].forEach(word);
    if (x) [x,-1,27,x+2,1,29].forEach(scalar);
    return bytes;
  }
  const cache = recipeCache();
  let key = host.adopt(cache.bake(fixture(0)));
  check(cache.stats().rasterized === 64, "initial grid");
  let localMs = 0, fullMs = 0;
  for (let step = 0; step < 12; ++step) {
    const phase = step%4;
    const encoded = fixture([27,27,31,0][phase]);
    const old = key;
    const plan=(z,costs=0)=>{
      new Float32Array(api.memory.buffer,input,6).set([2,0,z,62,0,z]);
      const id=api.bs_web_nav_plan_query(old,65535,0,.25,input,6,input,costs);
      check(id>0,"old plan");
      return id;
    };
    const clean=plan(4), dirty=plan(28), weighted=plan(4,1), cancelled=plan(4);
    check(api.bs_web_nav_forget_query(old,cancelled),"cancelled");
    const follow=(k,id)=>api.bs_web_nav_follow_query(k,id,input,0,out,96);
    if(phase===2){
      let refused=false;
      try { cache.bake(encoded,1).destroy(); }
      catch(error){ refused=error.message==="Tile rasterization budget exceeded"; }
      check(refused && follow(old,clean)===2 && cache.stats().rasterized===0 && search(old,[2,0,28,62,0,28])>2,"budget rollback");
    }
    let t = performance.now();
    key = host.replaceSelective(old, cache.bake(encoded,phase===1?0:2),cache);
    localMs += performance.now()-t;
    check(cache.stats().rasterized === [1,0,2,2][phase], "dirty tiles");
    check(search(old, [2,0,28]) === -4, "stale patch");
    t = performance.now();
    const reference = host.adopt(bakeRecipe(encoded));
    fullMs += performance.now()-t;
    const carry=id=>api.bs_web_nav_carry_query(key,old,id);
    check(api.bs_web_nav_carry_query(reference,old,clean)===-4,"unrelated generation");
    check(!carry(dirty) && !carry(weighted) && !carry(cancelled),"unsafe carry");
    const saved=carry(clean);
    check(saved>0 && !carry(clean) && follow(old,clean)===-4 && follow(key,clean)===-4,"one-shot transfer");
    check(follow(key,saved)===2,"direct");
    const kept=new Float32Array(api.memory.buffer,out,6).slice();
    check(search(reference,[2,0,4,62,0,4])===2 &&
      kept.every((v,i)=>new Float32Array(api.memory.buffer,out,6)[i]===v),"fresh direct oracle");
    for (let z = 4; z < 64; z+=8) {
      const endpoints = [2,0,z, 62,0,z];
      const n = search(key, endpoints);
      check(n >= 2 && (n > 2) === (z === 28 && phase !== 3), "detour");
      const path = new Float32Array(api.memory.buffer, out, 3*n).slice();
      check(search(reference, endpoints) === n, "fresh path count");
      const fresh = new Float32Array(api.memory.buffer, out, 3*n);
      check(path.every((v,i) => fresh[i] === v), "fresh path coordinates");
    }
    check(api.bs_web_nav_close(reference), "reference close");
  }
  const { bytes } = cache.stats();
  const hole=fixture(27);
  new Float32Array(hole.buffer,120,6).set([0,-1,0,8,1,8]);
  new Float32Array(api.memory.buffer,input,6).set([2,0,52,62,0,52]);
  const distant=api.bs_web_nav_plan_query(key,65535,0,.25,input,6,input,0);
  const shifted=host.replaceSelective(key,cache.bake(hole,4),cache);
  check(distant>0 && !api.bs_web_nav_carry_query(shifted,key,distant) &&
    search(shifted,[2,0,52,62,0,52])===2,"renumbered tile rejected");
  key=shifted;
  cache.clear();
  check(!cache.stats().bytes && search(key, [2,0,28,62,0,28]) === 2, "independent lifetime");
  check(api.bs_web_nav_close(key), "last close");
  return { localMs: localMs/12, fullMs: fullMs/12, bytes, routes: 96 };
}

function layers(host, api, input, out, cache, bytes) {
  const meta = api.blood_alloc(384, 16), costs = api.blood_alloc(8, 16);
  let key = host.adopt(cache.bake(bytes));
  try {
    const src = new Float32Array(api.memory.buffer, input, 6);
    const dst = new Float32Array(api.memory.buffer, out, 96);
    const data = new Uint32Array(api.memory.buffer, meta, 96);
    const detail = (mode, weight = 1, exclude = 0, capacity = 96) => {
      new Float32Array(api.memory.buffer, costs, 2).set([1, weight]);
      return api.bs_web_nav_detail_query(key, 65535, exclude, .5, input, 6, out, 96,
        meta, capacity, mode, costs, weight === 1 ? 0 : 2);
    };
    const simple = () => api.bs_web_nav_query(key, 65535, 0, .5, input, 6, out, 96);
    src.set([2,0,4, 14,0,4]);
    check(detail(0, .1) === -1 && detail(3) === -1, "invalid cost or mode");
    check(detail(0) === 2 && data[0] === 1 && data[3] === 2, "turns");
    check(detail(1) === 4 && data[4] === 1 && data[7] === 0, "mud boundaries");
    check(detail(2) > 4, "all crossings");
    data[0] = 99;
    check(detail(2,1,0,3) === -2 && data[0] === 99, "short metadata");
    check(detail(1,20) >= 3 && dst[5] >= 8, "weighted detour");
    const plan=()=>api.bs_web_nav_plan_query(key,65535,0,.5,input,6,costs,2);
    const weighted=plan();
    const follow=(id,n=3,cap=96)=>api.bs_web_nav_follow_query(key,id,input,n,out,cap);
    check(weighted>0 && follow(weighted,0)>2 && dst[5]>=8,"retain weighted path");
    check(simple() === 2, "legacy clears costs");
    check(follow(weighted,0)>2 && dst[5]>=8,"independent funnel");
    check(api.bs_web_nav_forget_query(key,weighted) && follow(weighted)===-4,"retired route");
    new Float32Array(api.memory.buffer,costs,2).set([1,1]);
    const id=plan();
    const pool=Array.from({length:255},()=>api.bs_web_nav_journey_query(key,65535,0,.5,input,6,costs,2));
    check(pool.every(slot=>slot>0) && new Set(pool).size===255,"shared journey budget");
    check(plan()===-5 && api.bs_web_nav_recover_query(key,id,key,65535,0,.5,input,6,costs,2)===-5,
          "saturation preserves current route");
    const retarget=(slot,mask=65535)=>api.bs_web_nav_retarget_query(key,slot,mask,0,.5,input,6,costs,2);
    const bursts=[];
    for(const width of [1,8,200]){
      let worst=0,start;
      const begin=performance.now();
      for(let i=0;i<200;i++){
        if(i%width===0)start=performance.now();
        const upper=i%2===1,z=2+(i%17)/4;
        src.set([2,upper?5.5:0,z,14,upper?8.5:0,z]);
        new Float32Array(api.memory.buffer,costs,2).set([1,i%4===0?20:1]);
        check(retarget(pool[i])===pool[i],"retarget in place");
        const n=follow(pool[i],0);
        check(n>=2 && dst[2]===z && dst[3*n-3]===14,"updated endpoints");
        check(upper?dst[3*n-2]>8:i%4===0?n>2&&dst[5]>=8:n===2,"updated path");
        if((i+1)%width===0)worst=Math.max(worst,performance.now()-start);
      }
      bursts.push({width,worstMs:worst,totalMs:performance.now()-begin});
    }
    src.set([2,0,4,14,0,4]);
    check(plan()===-5 && retarget(pool[0],0)===0,"reject excluded surface at capacity");
    new Float32Array(api.memory.buffer,costs,2).set([1,0]);
    check(retarget(pool[0])===-1 && follow(pool[0],0)>2 && dst[2]===2 && dst[5]>=8,"rollback");
    new Float32Array(api.memory.buffer,costs,2).set([1,1]);
    check(follow(pool[200],0)===2 && dst[2]===4,"unrelated path");
    const forget=slot=>api.bs_web_nav_forget_query(key,slot);
    check(forget(pool[0]) && retarget(pool[0])===-4,"release a slot");
    const fresh=plan();
    check(fresh>0 && !forget(pool[0]) && forget(fresh) && pool.slice(1).every(forget),"reuse without alias");
    src[0]=9;
    check(follow(id,3,3)===-2 && follow(id,0)===2 && dst[0]===2,"short output rollback");
    check(follow(id)===2 && dst[0]===9,"move through tile");
    const bench=fn=>{
      const start=performance.now();
      for(let i=0;i<1000;i++){
        src[0]=i%2?8.25:7.75;
        check(fn()===2 && dst[0]===src[0] && dst[3]===14,"seam crossing");
      }
      return performance.now()-start;
    };
    const timing={bursts,retainedUs:bench(()=>follow(id)),replannedUs:bench(simple)};
    src[0]=2;
    check(detail(0,1,2) >= 3 && dst[5] >= 8, "flag exclusion");
    src.set([2,5.5,4, 14,8.5,4]);
    check(detail(2) >= 2 && data[1] === 2 && dst[1] > 5 && dst[4] > 6, "ramp");
    src.set([7.9,7,4, 8.4,0,4]);
    const slide = mask => api.bs_web_nav_slide_query(key,mask,0,.5,input,6,out,3);
    check(slide(4) === 1 && Math.abs(dst[0]-8.4)<.01 && dst[1]>7, "stay on rising ramp");
    src.set([5.5,0,4, 6.5,0,4]);
    check(slide(1) === 1 && dst[0]<=6.25, "excluded strip");
    check(slide(3) === 1 && dst[0]===6.5, "passable strip");
    src.set([2,0,4, 14,8.5,4]);
    const n = -10000-detail(0);
    check(n > 0 && dst[3*n-2] < 1 && simple() === 0, "clamped partial");
    function closeAreas(...ids) {
      data.set(ids);
      return api.bs_web_nav_areas_query(key,meta,ids.length)>>>0;
    }
    src.set([2,0,4,14,0,4]);
    check(!closeAreas(1,1) && !closeAreas(63) && !closeAreas(62) && simple()===2,"invalid closure");
    const old=key;
    key=closeAreas(1);
    check(key && !api.bs_web_nav_close(old) && follow(id)===-4,"closed routes");
    check(!host.snapshot(key) && simple()>=3 && dst[5]>=8,"closed strip");
    const refused=cache.bake(bytes);
    check(!host.replace(key,refused) && !host.replaceSelective(key,refused,cache),"overlay still active");
    refused.destroy();
    check(!closeAreas(63) && simple()>=3,"rejected update preserves closure");
    src.set([2,5.5,4,14,8.5,4]);
    check(simple()>=2,"upper unchanged");
    key=closeAreas(2);
    check(key && simple()===0,"upper closed");
    src.set([2,0,4,14,0,4]);
    check(simple()===2,"lower restored");
    key=closeAreas(1,2);
    check(key && simple()>=3,"combined closure lower");
    src.set([2,5.5,4,14,8.5,4]);
    check(simple()===0,"combined closure upper");
    src.set([2,0,4,14,0,4]);
    const started=performance.now();
    for(let i=0;i<1000;i++) {
      key=closeAreas(i%2?1:2);
      check(key,"closure generation");
    }
    timing.areaUs=performance.now()-started;
    key=closeAreas();
    check(key && simple()===2 && host.snapshot(key),"restore flags");
    src.set([2,5.5,4,14,8.5,4]);
    check(api.bs_web_nav_query(key,4,0,.5,input,6,out,96)>=2,"original flags");
    src.set([2,0,4,14,0,4]);
    const reopened=plan();
    check(reopened>0 && follow(reopened)===2,"fresh corridor");
    const changed = bytes.slice();
    changed[changed.length-4] = 63;
    let rejected = false;
    try { cache.bake(changed).destroy(); } catch { rejected = true; }
    check(rejected, "reserved area");
    changed.set(bytes);
    for (const offset of [6, 2]) changed[changed.length-offset] = 8;
    cache.bake(changed).destroy();
    check(cache.stats().rasterized === cache.stats().tiles, "retag invalidates tiles");
    const replacement=host.replaceSelective(key,cache.bake(bytes),cache);
    check(!api.bs_web_nav_carry_query(replacement,key,reopened),"retagged route");
    check(follow(reopened)===-4 && api.bs_web_nav_close(replacement),"generation invalidation");
    return timing;
  } finally {
    api.bs_web_nav_close(key);
    api.blood_free(meta, 384);
    api.blood_free(costs, 8);
  }
}

async function verifyLines(host,api,recipes,reference){
  const { bakeRecipe } = await import("./recipe.mjs");
  const ptr = api.blood_alloc(32768,16);
  const f = new Float32Array(api.memory.buffer,ptr,8192);
  const u = new Uint32Array(api.memory.buffer,ptr,8192);
  let index=0;
  try {
    for(const recipe of recipes){
      const id=host.adopt(bakeRecipe(Uint8Array.from(recipe)));
      for(const mask of [65535,1,4]){
        const expected=reference[index++];
        const count=api.bs_web_nav_lines(id,mask,0,ptr,1024);
        check(count===expected.length,"line count "+count+" vs "+expected.length);
        for(let i=0;i<count;i++){
          const line=[...f.slice(8*i,8*i+6),u[8*i+6],u[8*i+7]];
          const match=expected.findIndex(other=>line.every((v,k)=>Math.abs(v-other[k])<1e-4));
          check(match>=0,"unmatched debug line "+line);
          expected.splice(match,1);
        }
        if(count){
          u[0]=99;
          check(api.bs_web_nav_lines(id,mask,0,ptr,count-1)===-2 && u[0]===99,"atomic bounds");
        }
      }
      check(api.bs_web_nav_close(id) && api.bs_web_nav_lines(id,1,0,ptr,1024)===-4,"stale lines");
    }
  } finally { api.blood_free(ptr,32768); }
}

function crossings(api,input,out,key) {
  const endpoints=new Float32Array(api.memory.buffer,input,6);
  const path=new Float32Array(api.memory.buffer,out,96);
  const info=api.blood_alloc(32,16);
  const data=new Uint32Array(api.memory.buffer,info,8);
  const xyz=new Float32Array(api.memory.buffer,info,6);
  const inspect=id=>api.bs_web_nav_passage_query(key,id,info,1);
  const ack=(id,link=42)=>api.bs_web_nav_ack_query(key,id,link,.05);
  const follow=(id,n=0)=>api.bs_web_nav_follow_query(key,id,input,n,out,96);
  const riders=[];
  try {
    for(let i=0;i<12;i++){
      const reverse=i%2===1;
      const start=reverse?22:2;
      const goal=reverse?2:22;
      endpoints.set([start,0,2,goal,0,2]);
      const id=api.bs_web_nav_journey_query(key,65535,0,.25,input,6,input,0);
      check(id>0 && inspect(id)===1 && data[6]===42 && data[7]>0,"passage");
      check(xyz[0]===(reverse?19:13) && xyz[3]===(reverse?13:19),"oriented endpoints");
      check(!ack(id) && follow(id)===2 && path[3]===xyz[0],"premature boarding");
      check(!api.bs_web_nav_recover_query(key,id,key,1,0,.25,input,6,input,0) && inspect(id)===1,"preserve on failure");
      riders.push({id,x:start,goal,entry:xyz[0],exit:xyz[3],done:false});
    }
    // Application-owned single cabin. Queueing and a 15-tick journey are
    // sample policy. Waiting actors remain on their departure polygon.
    const waiting=[];
    let cabin=null, arrived=0, peak=0;
    const start=performance.now();
    for(let tick=0;tick<500 && arrived<12;tick++){
      for(const r of riders){
        if(r.done || r.queued)continue;
        const target=r.crossed?r.goal:r.entry;
        r.x+=Math.max(-.25,Math.min(.25,target-r.x));
        endpoints.set([r.x,.125,2]);
        const n=follow(r.id,3);
        check(n>0 && path[0]===r.x && path[3*n-3]===target,"ground leg");
        if(r.x===target){
          if(r.crossed){r.done=true;arrived++}
          else{r.queued=true;waiting.push(r)}
        }
      }
      peak=Math.max(peak,waiting.length);
      if(!cabin && waiting.length)cabin={r:waiting.shift(),end:tick+15};
      if(cabin && tick===cabin.end){
        const {r}=cabin;
        check(!ack(r.id,41) && ack(r.id)===1 && !ack(r.id),"exactly once");
        check(inspect(r.id)===1 && data[6]===0 && follow(r.id)===2 && path[0]===r.exit,"arrival");
        r.x=r.exit;r.crossed=true;r.queued=false;cabin=null;
      }
    }
    check(arrived===12 && peak>=6,"crossing queue");
    return {arrived,peak,ms:performance.now()-start};
  } finally {
    for(const r of riders)api.bs_web_nav_forget_query(key,r.id);
    api.blood_free(info,32);
  }
}

async function verifySlopes(host,api,recipes,profiles){
  const {recipeCache}=await import("./recipe.mjs");
  const cache=recipeCache();
  const ptr=api.blood_alloc(32,16);
  const xyz=new Float32Array(api.memory.buffer,ptr,6);
  try {
    for(const index of [0,1,0]){
      const key=host.adopt(cache.bake(Uint8Array.from(recipes[index+3])));
      try {
        check(cache.stats().rasterized===cache.stats().tiles,"slope must invalidate rasterization");
        for(let i=0;i<49;i++){
          const x=2+i/4;
          for(const level of [0,1]){
            xyz.set([x,level?5+x/4:0,4]);
            const n=api.bs_web_nav_query(key,level?4:3,0,.5,ptr,3,ptr+12,3);
            const expected=profiles[index][2*i+level];
            check(expected===-1?n===0:n===1&&Math.abs(xyz[4]-expected)<1e-4,
                  "slope profile "+[index,i,level,n,xyz[4],expected]);
          }
        }
      } finally { api.bs_web_nav_close(key); }
    }
  } finally { cache.clear(); api.blood_free(ptr,32); }
}

async function windows(host,api,input,out,recipes,reference) {
  const {recipeCache,bakeRecipe}=await import("./recipe.mjs");
  const bytes=Uint8Array.from(recipes[2]);
  bytes[32]=16;
  const cache=recipeCache(), meta=api.blood_alloc(384,16);
  const split=[[0,0],[2,0],[3,0]], row=[...split,[1,0]];
  const src=new Float32Array(api.memory.buffer,input,6);
  const dst=new Float32Array(api.memory.buffer,out,96);
  const detail=k=>api.bs_web_nav_detail_query(k,65535,0,.5,input,6,out,96,meta,96,0,input,0);
  const simple=k=>api.bs_web_nav_query(k,65535,0,.5,input,6,out,96);
  const oracle=host.adopt(bakeRecipe(bytes));
  let key=0;
  function update(cells,budget) {
    const old=key;
    key=cache.stream(host,key,bytes,cells,budget);
    check(key && (!old || simple(old)===-4),"retired stream key");
  }
  function reject(cells,budget) {
    const before=JSON.stringify(cache.stats());
    let refused=false;
    try { cache.stream(host,key,bytes,cells,budget); } catch { refused=true; }
    check(refused && JSON.stringify(cache.stats())===before,"window rollback");
  }
  try {
    const linked=recipeCache();
    const linkBytes=Uint8Array.from(recipes[0]);
    const withLink=linked.stream(host,0,linkBytes,[[0,0],[1,0],[2,0]],3);
    let detached=false;
    try { linked.stream(host,withLink,linkBytes,[[0,0],[1,0]],1); } catch { detached=true; }
    src.set([2,0,2,22,0,2]);
    check(detached && linked.stats().tiles===3 && simple(withLink)===4,"link rollback");
    check(api.bs_web_nav_close(withLink),"release link window");
    linked.clear();
    reject(split,2);
    update([[0,0]],1);
    src.set([2,0,2,14,0,2]);
    check(detail(key)===0 && cache.stats().rasterized===1,"missing destination");
    reject([[0,0],[0,0]],2);
    reject([[4,0]],2);
    update(split,2);
    const sparseBytes=cache.stats().bytes;
    for(let floor=0;floor<2;floor++) {
      src.set([2,floor?5.5:0,2,14,floor?8.5:0,2]);
      const n=-10000-detail(key);
      check(n>0 && simple(key)===0,"partial only");
      const edge=dst.slice(3*n-3,3*n);
      reject(row,0);
      update(row,1);
      check(cache.stats().rasterized===1,"one activation");
      const count=detail(key);
      check(count>0,"stream route");
      const path=dst.slice(0,3*count);
      const observed=[...edge,...path.slice(-3)];
      check(observed.every((v,i)=>Math.abs(v-reference[6*floor+i])<.001),"native parity "+observed);
      check(detail(oracle)===count && path.every((v,i)=>v===dst[i]),"full route parity");
      const id=api.bs_web_nav_plan_query(key,65535,0,.5,input,6,input,0);
      const old=key;
      reject(split,0);
      const follow=()=>api.bs_web_nav_follow_query(old,id,input,0,out,96);
      check(id>0 && follow()>0,"failed edit kept route");
      update(split,1);
      check(follow()===-4 && !cache.stream(host,old,bytes,row,1),"stale corridor and update");
      check(!cache.stats().rasterized && cache.stats().bytes===sparseBytes,"evicted bytes");
    }
    const begin=performance.now();
    for(let i=0;i<30;i++) {
      key=cache.stream(host,key,bytes,row,1);
      key=cache.stream(host,key,bytes,split,1);
      check(key,"cycle");
    }
    const meanUs=(performance.now()-begin)*1000/60;
    const start=performance.now();
    for(let i=0;i<30;i++) bakeRecipe(bytes).destroy();
    return {meanUs, fullUs:(performance.now()-start)*1000/30, sparseBytes};
  } finally {
    cache.clear();
    api.bs_web_nav_close(key);
    api.bs_web_nav_close(oracle);
    api.blood_free(meta,384);
  }
}
