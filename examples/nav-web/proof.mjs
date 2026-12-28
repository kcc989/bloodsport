import { open } from "./client.mjs";

function check(ok, message) {
  if (!ok) throw new Error(message);
}

const ALL = 65535;

// One page session. It wraps each export with scratch memory for the points it reads and writes.
async function session() {
  const nav = await open("./nav.wasm"), { api, alloc, floats, words } = nav;
  const input = alloc(24), out = alloc(384), extra = alloc(32 * 24), costs = alloc(256);
  function put(points) {
    floats(input, points.length).set(points);
    return points.length / 3;
  }
  function price(list = []) {
    floats(costs, list.length).set(list);
    return list.length;
  }
  const path = n => [...floats(out, 3 * n)];
  return {
    ...nav, path, out, extra,
    query(key, points, { mask = ALL, exclude = 0, radius = 1, room = 32 } = {}) {
      const n = put(points);
      return api.bs_web_nav_query(key, mask, exclude, radius, input, n, out, room);
    },
    marked(key, points, { exclude = 0, room = 4 } = {}) {
      const n = put(points);
      return api.bs_web_nav_marked(key, ALL, exclude, 0.25, input, n, out, 4, extra, room);
    },
    // Give corners as {point, kind, area, link}.
    detail(key, points, { mode = 0, weights = [], exclude = 0, room = 32 } = {}) {
      const n = put(points), k = price(weights);
      const count = api.bs_web_nav_detail(key, ALL, exclude, 0.5, input, n, mode, costs, k, extra, room);
      const total = count < -10000 ? -10000 - count : Math.max(0, count);
      const corners = Array.from({ length: total }, (_, i) => {
        const at = extra + 24 * i, [kind, area, link] = words(at + 12, 3);
        return { point: [...floats(at, 3)], kind, area, link };
      });
      return { count, corners };
    },
    slide(key, points, mask) {
      const n = put(points);
      return api.bs_web_nav_slide(key, mask, 0, 0.5, input, n, out, 1);
    },
    plan(key, points, { mask = ALL, radius = 0.25, weights = [], jumps = false } = {}) {
      const n = put(points), k = price(weights);
      return api.bs_web_nav_plan(key, mask, 0, radius, input, n, costs, k, Number(jumps));
    },
    retarget(key, id, points, { mask = ALL, radius = 0.5, weights = [] } = {}) {
      const n = put(points), k = price(weights);
      return api.bs_web_nav_retarget(key, id, mask, 0, radius, input, n, costs, k);
    },
    follow(key, id, point = [], room = 32) {
      const n = put(point);
      return api.bs_web_nav_follow(key, id, input, n, out, room);
    },
    passage(key, id) {
      const code = api.bs_web_nav_passage(key, id, extra, 1);
      const f = [...floats(extra, 6)], [link, polygons] = words(extra + 24, 2);
      return { code, entry: f.slice(0, 3), exit: f.slice(3), link, polygons };
    },
    acknowledge: (key, id, link = 42, tolerance = 0.05) => api.bs_web_nav_acknowledge(key, id, link, tolerance),
    carry: api.bs_web_nav_carry, forget: api.bs_web_nav_forget, close: api.bs_web_nav_close,
    rasterized: api.bs_web_nav_rasterized, tiles: api.bs_web_nav_tiles,
    free() {
      for (const [at, size] of [[input, 24], [out, 384], [extra, 768], [costs, 256]]) api.blood_free(at, size);
    },
  };
}

// The BSN1 recipe format. See packages/nav/README.md.
function recipe(xyz, indices, { links = [], boxes = [], tile = 32 } = {}) {
  const bytes = new Uint8Array(48 + 4 * (xyz.length + indices.length) + 40 * links.length + 24 * boxes.length);
  const view = new DataView(bytes.buffer);
  let at = 0;
  const words = list => list.forEach(v => { view.setUint32(at, v, true); at += 4; });
  const scalars = list => list.forEach(v => { view.setFloat32(at, v, true); at += 4; });
  words([0x314e5342, xyz.length, indices.length, links.length, boxes.length]);
  scalars([0.25, 0.125, 45]);
  words([tile, 4, 1, 1]);
  scalars(xyz);
  words(indices);
  for (const l of links) {
    scalars([...l.entry, ...l.exit, 0.5]);
    words([2, Number(l.both), 42]);
  }
  scalars(boxes.flat());
  return bytes;
}

export async function test(recipes = [], reference = [], profiles = [], window = []) {
  const s = await session();
  const samples = recipes.map(r => Uint8Array.from(r));
  try {
    const single = basic(s);
    const local = localized(s);
    const queue = tiled(s);
    if (!samples.length) return { single, local, queue };
    const streaming = windows(s, samples, window);
    slopes(s, samples, profiles);
    lines(s, samples, reference);
    portable(s, samples);
    return { single, local, queue, streaming, layers: layers(s, samples[2]) };
  } finally { s.free(); }
}

// A U shape and an island. One world unit is four cells.
function basic(s) {
  const xyz = [], faces = [];
  function rect(x, z, x2, z2) {
    const i = xyz.length / 3;
    xyz.push(x,0,z, x,0,z2, x2,0,z2, x2,0,z);
    faces.push(i,i+1,i+2, i,i+2,i+3);
  }
  rect(0,0,4,6);
  rect(8,0,12,6);
  rect(0,6,12,10);
  rect(16,0,20,4);
  const data = recipe(xyz, faces, { tile: 128 });
  const key = s.restore(data);
  check(key, "bake");
  const ends = [2,0,2, 10,0,2];
  check(s.query(key, [2,0,2]) === 1 && s.path(1).join() === "2,0.125,2", "nearest");
  check(s.query(key, ends, { exclude: 1 }) === 0, "excluded");
  check(s.query(key, [2,0,2, 18,0,2]) === 0, "partial route");
  check(s.query(key, [2,NaN,2]) === -1 && s.query(key, []) === -1, "invalid point");
  check(s.query(key, ends, { mask: 65536 }) === -1, "invalid mask");
  check(s.query(key, ends, { room: 1 }) === -2 && s.path(1).join() === "2,0.125,2", "short output");
  const expected = [2,0.125,2, 3.5,0.125,6, 4,0.125,6.5, 8,0.125,6.5, 8.5,0.125,6, 10,0.125,2];
  const begin = performance.now();
  for (let i = 0; i < 1000; ++i) {
    check(s.query(key, ends) === 6, "corner count");
    check(s.path(6).every((v, j) => v === expected[j]), "corners " + s.path(6));
  }
  const meanUs = performance.now() - begin;
  check(s.close(key) === 1, "release");
  const second = s.restore(data);
  check(second && !s.close(key) && s.query(key, ends) === -4 && s.query(0n, ends) === -4, "stale");
  check(s.query(second, ends) === 6 && s.close(second), "replacement");
  return { meanUs };
}

// The same triangles, cells and route as the native nav_demo.
function tiled(s) {
  const xyz = [0,0,0, 0,0,4, 14,0,4, 14,0,0, 18,0,0, 18,0,4, 24,0,4, 24,0,0];
  const faces = [0,1,2, 0,2,3, 4,5,6, 4,6,7];
  const link = both => [{ entry: [13,0.125,2], exit: [19,0.125,2], both }];
  const start = performance.now();
  const key = s.restore(recipe(xyz, faces, { links: link(false) }));
  const bakeMs = performance.now() - start;
  check(key && s.tiles(key) === 3, "tile count");
  const route = (id, reverse = false, options) =>
    s.marked(id, reverse ? [22,0,2, 2,0,2] : [2,0,2, 22,0,2], options);
  function verify(id, reverse) {
    check(route(id, reverse) === 4, "linked path count");
    const path = s.path(4), marks = s.words(s.extra, 4);
    const xs = reverse ? [22,19,13,2] : [2,13,19,22];
    for (let i = 0; i < 4; ++i) {
      check(path[i*3] === xs[i] && path[i*3+1] === 0.125 && path[i*3+2] === 2, "XYZ mismatch");
      check(marks[i] === (i === 1 ? 42 : 0), "marker mismatch");
    }
  }
  check(s.query(key, [8,0.125,2], { radius: 0 }) === 1, "tile seam");
  check(s.query(key, [0.25,0.125,2], { radius: 0.24 }) === 0, "outside radius");
  check(s.query(key, [0.25,0.125,2], { radius: 0.25 }) === 1 && s.path(1).join() === "0.5,0.125,2", "edge");
  s.words(s.extra, 4).fill(99);
  check(route(key, true) === 0, "one-way");
  check(route(key, false, { exclude: 2 }) === 0, "link filter");
  check(route(key, false, { room: 2 }) === -2, "short markers");
  check(s.words(s.extra, 4).every(id => id === 99) && s.path(1).join() === "0.5,0.125,2", "partial write");
  const begin = performance.now();
  for (let i = 0; i < 1000; ++i) verify(key, false);
  const meanUs = performance.now() - begin;

  const saved = s.snapshot(key);
  const wall = [[7,-1,-1, 9,1,5]];
  check(!s.obstacles(key + 2n ** 40n, wall), "invalid key");
  const split = s.obstacles(key, wall);
  check(split && route(split) === 0, "closed crossing");
  check(s.snapshot(key) === null && !s.close(key) && !s.obstacles(key, []), "stale mesh");
  check(s.close(split), "close split");
  const restored = s.restore(saved);
  verify(restored, false);
  check(route(restored, true) === 0 && route(split) === -4, "restore direction");
  check(s.snapshot(restored).every((v, i) => v === saved[i]), "stable recipe");
  check(s.close(restored), "close restored");
  const two = s.restore(recipe(xyz, faces, { links: link(true) }));
  verify(two, true);
  const queue = crossings(s, two);
  verify(two, true);
  check(s.close(two), "close bidirectional");
  return { bakeMs, meanUs, queue };
}

// Twelve riders share one cabin over a jump. The queue and the 15 ticks belong to this sample.
function crossings(s, key) {
  const riders = [];
  for (let i = 0; i < 12; i++) {
    const reverse = i%2 === 1, start = reverse ? 22 : 2, goal = reverse ? 2 : 22;
    const id = s.plan(key, [start,0,2, goal,0,2], { jumps: true });
    const info = s.passage(key, id);
    check(id > 0 && info.code === 1 && info.link === 42 && info.polygons > 0, "passage");
    check(info.entry[0] === (reverse ? 19 : 13) && info.exit[0] === (reverse ? 13 : 19), "oriented ends");
    check(!s.acknowledge(key, id) && s.follow(key, id) === 2 && s.path(2)[3] === info.entry[0], "premature boarding");
    riders.push({ id, x: start, goal, entry: info.entry[0], exit: info.exit[0] });
  }
  const waiting = [];
  let cabin = null, arrived = 0, peak = 0;
  const start = performance.now();
  for (let tick = 0; tick < 500 && arrived < 12; tick++) {
    for (const r of riders) {
      if (r.done || r.queued) continue;
      const target = r.crossed ? r.goal : r.entry;
      r.x += Math.max(-.25, Math.min(.25, target - r.x));
      const n = s.follow(key, r.id, [r.x, .125, 2]);
      check(n > 0 && s.path(n)[0] === r.x && s.path(n)[3*n-3] === target, "ground leg");
      if (r.x !== target) continue;
      if (r.crossed) { r.done = true; arrived++; }
      else { r.queued = true; waiting.push(r); }
    }
    peak = Math.max(peak, waiting.length);
    if (!cabin && waiting.length) cabin = { r: waiting.shift(), end: tick + 15 };
    if (cabin && tick === cabin.end) {
      const { r } = cabin;
      check(!s.acknowledge(key, r.id, 41) && s.acknowledge(key, r.id) === 1 && !s.acknowledge(key, r.id), "exactly once");
      check(s.passage(key, r.id).link === 0 && s.follow(key, r.id) === 2 && s.path(1)[0] === r.exit, "arrival");
      Object.assign(r, { x: r.exit, crossed: true, queued: false });
      cabin = null;
    }
  }
  check(arrived === 12 && peak >= 6, "crossing queue");
  const ms = performance.now() - start;
  for (const r of riders) check(s.forget(key, r.id) && !s.forget(key, r.id), "forget once");
  return { arrived, peak, ms };
}

// The same flat 8 by 8 tile grid and obstacle sequence as nav_demo.updates.
function localized(s) {
  const floor = boxes => recipe([0,0,0, 0,0,64, 64,0,64, 64,0,0], [0,1,2, 0,2,3], { boxes });
  const box = x => x ? [[x,-1,27, x+2,1,29]] : [];
  let key = s.restore(floor([])), localMs = 0, fullMs = 0;
  check(key && s.rasterized(key) === 64, "initial grid");
  for (let step = 0; step < 12; ++step) {
    const phase = step%4, boxes = box([27,27,31,0][phase]), old = key;
    const plan = (z, weights = []) => {
      const id = s.plan(old, [2,0,z, 62,0,z], { weights });
      check(id > 0, "old plan");
      return id;
    };
    const clean = plan(4), dirty = plan(28), weighted = plan(4, [1]), cancelled = plan(4);
    check(s.forget(old, cancelled), "cancelled");
    if (phase === 2) {
      check(!s.obstacles(old, boxes, 1, true) && s.follow(old, clean) === 2 && s.rasterized(old) === 0 &&
        s.query(old, [2,0,28, 62,0,28]) > 2, "budget rollback");
    }
    let t = performance.now();
    key = s.obstacles(old, boxes, phase === 1 ? 0 : 2, true);
    localMs += performance.now() - t;
    check(key && s.rasterized(key) === [1,0,2,2][phase], "changed tiles");
    check(s.query(old, [2,0,28]) === -4, "stale patch");
    t = performance.now();
    const oracle = s.restore(floor(boxes));
    fullMs += performance.now() - t;
    check(!s.carry(oracle, old, clean), "unrelated generation");
    check(![dirty, weighted, cancelled].some(id => s.carry(key, old, id)), "unsafe carry");
    const kept = s.carry(key, old, clean);
    check(kept > 0 && !s.carry(key, old, clean) && s.follow(old, clean) === -4, "one-shot transfer");
    check(s.follow(key, kept) === 2, "direct");
    const straight = s.path(2);
    check(s.query(oracle, [2,0,4, 62,0,4]) === 2 && s.path(2).every((v, i) => v === straight[i]), "same direct path");
    for (let z = 4; z < 64; z += 8) {
      const ends = [2,0,z, 62,0,z], n = s.query(key, ends);
      check(n >= 2 && (n > 2) === (z === 28 && phase !== 3), "detour");
      const path = s.path(n);
      check(s.query(oracle, ends) === n && s.path(n).every((v, i) => v === path[i]), "same path as a full bake");
    }
    check(s.close(oracle), "oracle close");
  }
  const distant = s.plan(key, [2,0,52, 62,0,52]);
  const shifted = s.obstacles(key, [[0,-1,0, 8,1,8]], 4, true);
  check(distant > 0 && shifted && !s.carry(shifted, key, distant) &&
    s.query(shifted, [2,0,52, 62,0,52]) === 2, "renumbered tile rejected");
  check(s.close(shifted), "last close");
  return { localMs: localMs/12, fullMs: fullMs/12, routes: 96 };
}

// Recipes that the native build saved.
function portable(s, [open, closed]) {
  const wrong = open.slice();
  wrong[144] = 99;
  const detached = open.slice();
  new DataView(detached.buffer).setFloat32(192, 16, true);
  for (const bad of [wrong, detached, closed.subarray(1), open.subarray(0, 96)]) check(!s.restore(bad), "bad recipe");
  const source = s.restore(open), ends = [2,0,2, 22,0,2];
  check(s.rasterized(source) === 3 && s.marked(source, ends) === 4, "native recipe");
  check(s.snapshot(source).every((v, i) => v === open[i]), "same bytes as native");
  const pending = s.plan(source, ends, { jumps: true });
  check(pending > 0 && s.plan(source, ends) === 0, "opt-in links");
  check(s.retarget(source, pending, ends, { radius: 0.25 }) === -6, "a pending jump cannot be skipped");
  const local = s.plan(source, [20,0,2, 22,0,2]);
  const split = s.obstacles(source, [[7,-1,-1, 9,1,5]], 2, true);
  check(split && s.rasterized(split) === 2, "two seam tiles");
  check(s.snapshot(split).every((v, i) => v === closed[i]), "same blocked recipe as native");
  check(!s.carry(split, source, pending) && s.carry(split, source, local) > 0, "only the clear island carries");
  check(s.acknowledge(source, pending) === -4, "stale acknowledgement");
  check(s.plan(split, ends, { jumps: true }) === 0 && s.marked(split, ends) === 0, "blocked");
  const reopened = s.obstacles(split, [], 2);
  check(s.plan(reopened, [10,0,2, 22,0,2], { jumps: true }) > 0 && s.marked(reopened, ends) === 4, "replan");
  check(s.close(reopened), "portable close");
}

function layers(s, data) {
  let key = s.restore(data);
  const lower = [2,0,4, 14,0,4], upper = [2,5.5,4, 14,8.5,4];
  const simple = (ends, options) => s.query(key, ends, { radius: 0.5, ...options });
  check(s.detail(key, lower, { weights: [1, .1] }).count === -1 && s.detail(key, lower, { mode: 3 }).count === -1, "bad cost or mode");
  let d = s.detail(key, lower);
  check(d.count === 2 && d.corners[0].kind === 1 && d.corners[1].kind === 2, "turns");
  d = s.detail(key, lower, { mode: 1 });
  check(d.count === 4 && d.corners[1].area === 1 && d.corners[2].area === 0, "mud boundaries");
  check(s.detail(key, lower, { mode: 2 }).count > 4, "all crossings");
  s.words(s.extra, 1)[0] = 99;
  check(s.detail(key, lower, { room: 1 }).count === -2 && s.words(s.extra, 1)[0] === 99, "short corners");
  d = s.detail(key, lower, { mode: 1, weights: [1, 20] });
  check(d.count >= 3 && d.corners[1].point[2] >= 8, "weighted detour");
  check(s.detail(key, lower, { exclude: 2 }).corners[1].point[2] >= 8, "flag exclusion");
  d = s.detail(key, upper, { mode: 2 });
  check(d.count >= 2 && d.corners[0].area === 2 && d.corners[0].point[1] > 5 && d.corners[1].point[1] > 6, "ramp");
  d = s.detail(key, [2,0,4, 14,8.5,4]);
  check(d.count < -10000 && d.corners.at(-1).point[1] < 1 && simple([2,0,4, 14,8.5,4]) === 0, "clamped partial");

  const plan = weights => s.plan(key, lower, { radius: 0.5, weights });
  const weighted = plan([1, 20]);
  check(weighted > 0 && s.follow(key, weighted) > 2 && s.path(2)[5] >= 8, "keep the weighted path");
  check(simple(lower) === 2 && s.follow(key, weighted) > 2, "costs do not leak");
  check(s.forget(key, weighted) && s.follow(key, weighted) === -4, "retired route");
  const first = plan([1, 1]);
  const pool = Array.from({ length: 255 }, () => s.plan(key, lower, { radius: 0.5, weights: [1, 1], jumps: true }));
  check(pool.every(id => id > 0) && new Set(pool).size === 255 && plan([1, 1]) === -5, "shared budget");
  const bursts = [];
  for (const width of [1, 8, 200]) {
    let worst = 0, start;
    const begin = performance.now();
    for (let i = 0; i < 200; i++) {
      if (i%width === 0) start = performance.now();
      const up = i%2 === 1, z = 2 + (i%17)/4;
      const ends = [2,up ? 5.5 : 0,z, 14,up ? 8.5 : 0,z];
      check(s.retarget(key, pool[i], ends, { weights: [1, i%4 === 0 ? 20 : 1] }) === pool[i], "retarget in place");
      const n = s.follow(key, pool[i]), path = s.path(n);
      check(n >= 2 && path[2] === z && path[3*n-3] === 14, "updated ends");
      check(up ? path[3*n-2] > 8 : i%4 === 0 ? n > 2 && path[5] >= 8 : n === 2, "updated path");
      if ((i+1)%width === 0) worst = Math.max(worst, performance.now() - start);
    }
    bursts.push({ width, worstMs: worst, totalMs: performance.now() - begin });
  }
  check(s.retarget(key, pool[0], lower, { mask: 0 }) === 0 && s.retarget(key, pool[0], lower, { weights: [1, 0] }) === -1 &&
    s.follow(key, pool[0]) > 2 && s.path(2)[5] >= 8, "a refused change keeps the path");
  check(s.follow(key, pool[200]) === 2 && s.path(1)[2] === 4, "unrelated path");
  check(s.forget(key, pool[0]) && s.retarget(key, pool[0], lower) === -4, "release a slot");
  const fresh = plan([1, 1]);
  check(fresh > 0 && !s.forget(key, pool[0]) && s.forget(key, fresh) &&
    pool.slice(1).every(id => s.forget(key, id)), "reuse without alias");
  check(s.follow(key, first, [9,0,4], 1) === -2 && s.follow(key, first) === 2 && s.path(1)[0] === 2, "short output keeps the start");
  const bench = step => {
    const start = performance.now();
    for (let i = 0; i < 1000; i++) {
      const x = i%2 ? 8.25 : 7.75;
      check(step(x) === 2 && s.path(2)[0] === x && s.path(2)[3] === 14, "seam crossing");
    }
    return performance.now() - start;
  };
  const retainedUs = bench(x => s.follow(key, first, [x,0,4]));
  const replannedUs = bench(x => simple([x,0,4, 14,0,4]));
  const near = (a, b) => Math.abs(a - b) < .01;
  check(s.slide(key, [7.9,7,4, 8.4,0,4], 4) === 1 && near(s.path(1)[0], 8.4) && s.path(1)[1] > 7, "stay on the ramp");
  check(s.slide(key, [5.5,0,4, 6.5,0,4], 1) === 1 && s.path(1)[0] <= 6.25, "excluded strip");
  check(s.slide(key, [5.5,0,4, 6.5,0,4], 3) === 1 && s.path(1)[0] === 6.5, "passable strip");

  // Close ground areas and open them again.
  for (const bad of [[1,1], [63], [62]]) check(!s.areas(key, bad) && simple(lower) === 2, "invalid closure");
  const old = key;
  key = s.areas(key, [1]);
  check(key && !s.close(old) && s.follow(old, first) === -4, "closed routes");
  check(!s.snapshot(key) && !s.obstacles(key, []) && simple(lower) >= 3 && s.path(2)[5] >= 8, "closed strip");
  check(simple(upper) >= 2, "upper unchanged");
  key = s.areas(key, [2]);
  check(simple(upper) === 0 && simple(lower) === 2, "upper closed");
  key = s.areas(key, [1,2]);
  check(simple(upper) === 0 && simple(lower) >= 3, "both closed");
  const started = performance.now();
  for (let i = 0; i < 1000; i++) {
    key = s.areas(key, [i%2 ? 1 : 2]);
    check(key, "closure generation");
  }
  const areaUs = performance.now() - started;
  key = s.areas(key, []);
  check(key && simple(lower) === 2 && s.snapshot(key), "open again");
  check(simple(upper, { mask: 4 }) >= 2, "original flags");

  // Raise the ramp, then refuse a recipe that has another shape.
  const raised = data.slice(), view = new DataView(raised.buffer);
  for (const i of [10, 11]) view.setFloat32(48 + 12*i + 4, 5.25, true);
  const kept = plan([]);
  const high = s.heights(key, raised, 64, true);
  check(high && s.query(high, [2,5.5,4], { radius: 0.5 }) === 1, "new heights");
  check(s.follow(key, kept) === -4 && !s.heights(high, data.subarray(0, 100)), "retired and refused");
  const reserved = data.slice();
  reserved[reserved.length-4] = 63;
  check(!s.restore(reserved), "reserved area");
  check(s.close(high), "close layers");
  return { bursts, retainedUs, replannedUs, areaUs };
}

function lines(s, samples, reference) {
  const at = s.alloc(32768);
  let index = 0;
  for (const data of samples) {
    const key = s.restore(data);
    for (const mask of [ALL, 1, 4]) {
      const expected = reference[index++];
      const count = s.api.bs_web_nav_lines(key, mask, 0, at, 1024);
      check(count === expected.length, `line count ${count} and ${expected.length}`);
      for (let i = 0; i < count; i++) {
        const line = [...s.floats(at + 32*i, 6), ...s.words(at + 32*i + 24, 2)];
        check(line.every((v, k) => v === expected[i][k]), "line differs from native " + line);
      }
      if (count) {
        s.words(at, 1)[0] = 99;
        check(s.api.bs_web_nav_lines(key, mask, 0, at, count-1) === -2 && s.words(at, 1)[0] === 99, "short lines");
      }
    }
    check(s.close(key) && s.api.bs_web_nav_lines(key, 1, 0, at, 1024) === -4, "stale lines");
  }
  s.api.blood_free(at, 32768);
}

// The height of both floors must be the same as in the native build.
function slopes(s, samples, profiles) {
  for (const index of [0, 1]) {
    const key = s.restore(samples[index+3]);
    check(key && s.rasterized(key) > 0, "slope bake");
    for (let i = 0; i < 49; i++) {
      const x = 2 + i/4;
      for (const level of [0, 1]) {
        const n = s.query(key, [x,level ? 5 + x/4 : 0,4], { mask: level ? 4 : 3, radius: 0.5 });
        const expected = profiles[index][2*i+level];
        check(expected === -1 ? n === 0 : n === 1 && s.path(1)[1] === expected, "slope profile " + [index, i, level]);
      }
    }
    s.close(key);
  }
}

function windows(s, samples, reference) {
  const linked = s.restoreTiles(samples[0], [[0,0], [1,0], [2,0]], 3);
  check(linked && !s.stream(linked, [[0,0], [1,0]], 1) && s.marked(linked, [2,0,2, 22,0,2]) === 4, "link rollback");
  check(s.close(linked), "release link window");

  const data = samples[2].slice();
  data[32] = 16;
  const split = [[0,0], [2,0], [3,0]], row = [...split, [1,0]];
  const simple = (key, ends) => s.query(key, ends, { radius: 0.5 });
  const oracle = s.restore(data);
  check(!s.restoreTiles(data, split, 2), "first window over budget");
  let key = s.restoreTiles(data, [[0,0]], 1);
  check(s.detail(key, [2,0,2, 14,0,2]).count === 0 && s.rasterized(key) === 1, "missing destination");
  function update(cells, budget) {
    const old = key;
    key = s.stream(key, cells, budget);
    check(key && s.rasterized(old) === 0 && simple(old, [2,0,2]) === -4, "retired stream mesh");
  }
  for (const bad of [[[0,0], [0,0]], [[4,0]]]) check(!s.stream(key, bad, 2), "bad window");
  update(split, 2);
  for (let floor = 0; floor < 2; floor++) {
    const ends = [2,floor ? 5.5 : 0,2, 14,floor ? 8.5 : 0,2];
    const part = s.detail(key, ends);
    check(part.count < -10000 && simple(key, ends) === 0, "partial only");
    check(!s.stream(key, row, 0), "row over budget");
    update(row, 1);
    check(s.rasterized(key) === 1, "one activation");
    const full = s.detail(key, ends), fresh = s.detail(oracle, ends);
    const seen = [...part.corners.at(-1).point, ...full.corners.at(-1).point];
    check(seen.every((v, i) => v === reference[6*floor+i]), "same as native " + seen);
    check(JSON.stringify(full) === JSON.stringify(fresh), "same as a full bake");
    const id = s.plan(key, ends, { radius: 0.5 }), old = key;
    check(!s.stream(key, split, 0) && id > 0 && s.follow(key, id) > 0, "failed edit kept the route");
    update(split, 1);
    check(s.follow(old, id) === -4 && !s.stream(old, row, 1) && !s.rasterized(key), "stale corridor and update");
  }
  const begin = performance.now();
  for (let i = 0; i < 30; i++) {
    key = s.stream(s.stream(key, row, 1), split, 1);
    check(key, "cycle");
  }
  const meanUs = (performance.now() - begin) * 1000/60;
  const start = performance.now();
  for (let i = 0; i < 30; i++) s.close(s.restore(data));
  const fullUs = (performance.now() - start) * 1000/30;
  check(s.close(key) && s.close(oracle), "close windows");
  return { meanUs, fullUs };
}
