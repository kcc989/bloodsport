// Check every compacted row against the original world and every phase
// before measuring the browser. The same runner order is never assumed.
import {readFileSync} from "node:fs";
import {join} from "node:path";
import assert from "node:assert/strict";
import {bridge,reader} from "./solver.mjs";
const file = name => readFileSync(join(process.argv[2],"web",name));
const load = (name,env={}) => new WebAssembly.Instance(new WebAssembly.Module(file(name+".wasm")),{env}).exports;
const host = bridge(load("solver")), app = load("app",host.env);
app.__wasm_call_ctors?.();
const bytes = (ptr,n) => new Uint8Array(app.memory.buffer,ptr,n);
const alloc = n => app.blood_alloc(n,16);
const mesh = file("knight.glb"), src=alloc(mesh.length), bind=alloc(10280*48), poses=alloc(120*64*48);
const indices=alloc(65536*4), counts=alloc(16), view=alloc(112), ground=alloc(64);
const n=200, stride=41*48, state=alloc(app.crowd_size()*4), travel=alloc(16*n);
const ids=alloc(n*4), full=alloc(n*stride), selected=alloc(50*stride), tiered=alloc(50*stride);
bytes(src,mesh.length).set(mesh);
bytes(state,app.crowd_size()*4).fill(0);
assert.equal(app.rig_textured(src,mesh.length,50,bind,10280,poses,120*64,indices,65536,counts,4,0.8),1);
assert.equal(app.rig_batch(bind,3716,poses,120*41,ground,4,view,1,full,50*41,0,50,2560,1440,.24,1,1,0),1);
const key = app.crowd_bake(src,mesh.length);
assert.ok(key);
assert.equal(app.crowd_open(state,199),0);
assert.equal(app.crowd_open(state,n),1);
const sample=reader(host,app,state,travel,2,n);
const active=Array.from({length:n},(_,i)=>i).filter(i=>i*37%200<50);
assert.equal(app.crowd_select(state,n,view,1,ids,n-1,1),0);
let changed=0;
for(let tick=0;tick<96;tick++){
  host.reset();
  assert.equal(app.crowd_advance(state,n),1);
  assert.equal(sample(tick),1);
  assert.equal(host.calls,202);
  const before=app.crowd_allocs();
  assert.equal(app.crowd_select(state,n,view,1,ids,n,0),200);
  assert.equal(app.crowd_pose(key,state,n,ids,n,full,n*41,tick,0),1);
  assert.equal(app.crowd_select(state,n,view,1,ids,n,1),50);
  assert.deepEqual([...new Uint32Array(app.memory.buffer,ids,50)],active);
  assert.equal(app.crowd_pose(key,state,n,ids,50,selected,50*41,tick,0),1);
  assert.equal(app.crowd_pose(key,state,n,ids,50,tiered,50*41,tick,1),1);
  assert.equal(app.crowd_allocs(),before);
  for(const [k,i] of active.entries()){
    const a=bytes(selected+k*stride,stride);
    assert.deepEqual(a,bytes(full+i*stride,stride));
    const same=Buffer.compare(a,bytes(tiered+k*stride,stride))===0;
    if(i*37%200>=20) assert.ok(same);
    else if(!same) changed++;
  }
}
assert.ok(changed>0);
assert.equal(app.crowd_pose(key,state,n,ids,50,selected,50*41-1,0,0),0);
new Uint32Array(app.memory.buffer,ids,50)[1]=0;
assert.equal(app.crowd_pose(key,state,n,ids,50,selected,50*41,0,0),0);
app.crowd_release(key);
assert.equal(app.crowd_close(state,n),1);
console.log("96 steps, 4800 matching palette rows, changed far poses",changed);
