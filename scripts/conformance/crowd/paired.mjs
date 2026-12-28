// Paired CPU timing with the same compiled WASM modules, clip and body setup.
// Usage: node paired.mjs PROJECT NEW_REPORT.json
import {readFileSync, writeFileSync} from "node:fs";
import {join} from "node:path";
import {createHash} from "node:crypto";
import assert from "node:assert/strict";
import {bridge,reader,modes,crossings} from "./solver.mjs";

const root = process.argv[2], output = process.argv[3];
const build = JSON.parse(readFileSync(join(root,"build.json")));
const hash = data => createHash("sha256").update(data).digest("hex");
function read(name) {
  const data = readFileSync(join(root,"web",name));
  assert.equal(hash(data),build.sha256[name],name);
  return data;
}
assert.equal(hash(readFileSync(new URL("solver.mjs",import.meta.url))),build.sha256["solver.mjs"]);
const mesh = read("knight.glb");
const appModule = new WebAssembly.Module(read("app.wasm"));
const physicsModule = new WebAssembly.Module(read("solver.wasm"));
const n = 50, nj = 41, np = n*nj, nv = 3716, ticks = 1200, warmup = 120;
const now = () => performance.now();

function client(mode) {
  const solver = new WebAssembly.Instance(physicsModule).exports;
  const host = bridge(solver);
  const app = new WebAssembly.Instance(appModule,{env:host.env}).exports;
  app.__wasm_call_ctors?.();
  const blocks = [];
  function alloc(size) {
    const p = app.blood_alloc(size,16) >>> 0;
    assert.ok(p);
    blocks.push([p,size]);
    return p;
  }
  const bytes = (p,len) => Buffer.from(app.memory.buffer,p,len);
  const size = app.crowd_size(), state = alloc(size), travel = alloc(16*n);
  const source = alloc(mesh.length), bind = alloc(nv*48), poses = alloc(120*nj*48);
  const indices = alloc(65536*4), counts = alloc(16), view = alloc(112);
  const vertices = alloc(64), joints = alloc(np*48);
  bytes(state,size).fill(0);
  assert.equal(app.crowd_open(state,n),1);
  bytes(source,mesh.length).set(mesh);
  assert.equal(app.rig_textured(source,mesh.length,50,bind,nv,poses,120*nj,indices,65536,counts,4,.8),1);
  assert.equal(app.crowd_read(state,n,0,travel,n,2),0);
  const sample = reader(host,app,state,travel,mode);
  const rows = [];
  return {
    rows,
    save: () => host.save(app,state),
    travel: () => bytes(travel,n*4),
    roots: () => bytes(state,size),
    palette: () => bytes(joints,np*48),
    step(tick) {
      const blood = app.crowd_allocs(), rust = solver.crowd_requests();
      host.reset();
      const t = now();
      const advanced = app.crowd_advance(state,n);
      const t1 = now();
      const sampled = sample(tick);
      const t2 = now();
      const pose = app.rig_batch(bind,nv,poses,120*nj,vertices,4,view,1,joints,np,
        Math.floor(tick*2.5)%120,n,2560,1440,.24,1,1,0);
      const placed = app.crowd_place(state,n,joints,np);
      const t3 = now();
      assert.ok(advanced && sampled && pose && placed);
      assert.equal(bytes(view,112).readUInt32LE(100),n);
      assert.equal(host.calls,crossings[mode]);
      if (tick >= warmup) rows.push({step_us:(t1-t)*1000, read_us:(t2-t1)*1000,
        pose_us:(t3-t2)*1000, simulation_us:(t3-t)*1000, solver_calls:host.calls,
        blood_allocs:Number(app.crowd_allocs()-blood), rust_requests:solver.crowd_requests()-rust});
    },
    close() {
      assert.equal(app.crowd_close(state,n),1);
      for (const [p,len] of blocks) app.blood_free(p,len);
    },
  };
}

function summarize(rows) {
  const stats = {};
  for (const key of Object.keys(rows[0])) {
    const values = rows.map(row=>row[key]).sort((a,b)=>a-b);
    const at = q => +values[Math.ceil(values.length*q)-1].toFixed(4);
    stats[key] = {p50:at(.5), p95:at(.95), max:at(1)};
  }
  return stats;
}

const clients = modes.map((_,i)=>client(i));
const [scalar, ...others] = clients;
function compare(field,label) {
  const first = Buffer.from(scalar[field]());
  for (const other of others) assert.ok(first.equals(other[field]()),label);
  return first;
}
try {
  const initial = compare("save","initial save");
  for (let tick=0; tick<ticks; tick++) {
    // Rotate execution order. Leave all comparisons outside the timers.
    for (let i=0;i<clients.length;i++) clients[(tick+i)%clients.length].step(tick);
    for (const field of ["travel","roots","palette"]) compare(field,field+" at "+tick);
  }
  const final = compare("save","final save");
  assert.notEqual(hash(initial),hash(final));
  const report = {build, node:process.version, platform:process.platform, arch:process.arch,
    ticks,warmup,initial_sha256:hash(initial),final_sha256:hash(final),final_bytes:final.length,
    palette_sha256:hash(scalar.palette()),
    ...Object.fromEntries(modes.map((name,i)=>[name,summarize(clients[i].rows)]))};
  writeFileSync(output,JSON.stringify(report,null,2)+"\n",{flag:"wx"});
  console.log(report.final_sha256,...modes.map(name=>report[name]));
} finally {
  for (const c of clients) c.close();
}
