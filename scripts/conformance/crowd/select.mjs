// Check every compacted row against the original world and every phase
// before measuring the browser. The same runner order is never assumed.
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {join} from "node:path";
import assert from "node:assert/strict";
import {bridge,reader} from "./solver.mjs";
const build = JSON.parse(readFileSync(join(process.argv[2],"build.json")));
const digest = data => createHash("sha256").update(data).digest("hex");
const file = name => {
  const data = readFileSync(join(process.argv[2],"web",name));
  assert.equal(digest(data),build.sha256[name]);
  return data;
};
assert.equal(digest(readFileSync(new URL("solver.mjs",import.meta.url))),build.sha256["solver.mjs"]);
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
const baseline=alloc(3716*16), coarse=alloc(3716*16);
let changed=0, squared=0, peak=0, radius=0;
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
  // Index 0 is a far-row runner. Its first 48 ticks visit every phase of
  // the only clip. Skinned world positions use a 0.21 scene scale.
  if (tick<48) {
    assert.equal(app.crowd_surface(bind,3716,selected,41,baseline,3716),1);
    assert.equal(app.crowd_surface(bind,3716,tiered,41,coarse,3716),1);
    const a=new Float32Array(app.memory.buffer,baseline,3716*4);
    const b=new Float32Array(app.memory.buffer,coarse,3716*4);
    const [x,y,z]=new Float32Array(app.memory.buffer,travel+4*n,3);
    for(let p=0;p<a.length;p+=4){
      const error=Math.hypot(a[p]-b[p],a[p+1]-b[p+1],a[p+2]-b[p+2]);
      peak=Math.max(peak,error);
      squared+=error*error;
      for(const row of [a,b]) radius=Math.max(radius,Math.hypot(
        row[p]-x*.21,row[p+1]-(y-.3)*.21,row[p+2]-(z-(tick+1)/30)*.21));
    }
  }
  for(const [k,i] of active.entries()){
    const a=bytes(selected+k*stride,stride);
    assert.deepEqual(a,bytes(full+i*stride,stride));
    const same=Buffer.compare(a,bytes(tiered+k*stride,stride))===0;
    if(i*37%200>=20) assert.ok(same);
    else if(!same) changed++;
  }
}
assert.equal(changed,1440);
assert.ok(radius<4.5*.21 && Number.isFinite(peak) && peak>0);
assert.equal(app.crowd_pose(key,state,n,ids,50,selected,50*41-1,0,0),0);
new Uint32Array(app.memory.buffer,ids,50)[1]=0;
assert.equal(app.crowd_pose(key,state,n,ids,50,selected,50*41,0,0),0);
app.crowd_release(key);
assert.equal(app.crowd_close(state,n),1);
console.log(JSON.stringify({revision:build.revision,app:build.sha256["app.wasm"],node:process.version,
  steps:96,matching_palettes:4800,changed_far_poses:changed,vertices:3716*48,
  peak,rms:Math.sqrt(squared/(3716*48)),radius},null,2));
