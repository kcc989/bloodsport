// Validate the opaque state, tracking camera and every root shift without a GPU.
import {readFileSync} from "node:fs";
import {join} from "node:path";
import assert from "node:assert/strict";

const load = (name, env={}) => new WebAssembly.Instance(
  new WebAssembly.Module(readFileSync(join(process.argv[2], "web", name+".wasm"))), {env}).exports;
const solver = load("solver"), app = load("app", solver);
app.__wasm_call_ctors?.();
const size = app.crowd_size(), bytes = 50*41*48;
const state = app.blood_alloc(size,16), travel = app.blood_alloc(200,16), joints = app.blood_alloc(bytes,16);
new Uint8Array(app.memory.buffer,state,size).fill(0);
assert.equal(app.crowd_open(state,49),0);
assert.equal(app.crowd_open(state,50),1);
assert.equal(app.crowd_open(state,50),0);
assert.equal(app.crowd_step(state,50,0,travel,49),0);
assert.equal(solver.bsp_gather_abi(),65536);
assert.equal(app.crowd_ids(state,50,travel,49),0);
const world = app.crowd_ids(state,50,travel,50);
assert.ok(world);
const token = solver.bsp_gather_begin(world,50,3);
assert.ok(token);
const ids = Array.from(new Uint32Array(app.memory.buffer,travel,50));
assert.equal(solver.bsp_gather_bind(world,token,50,ids[0]),0);
assert.equal(solver.bsp_gather_bind(world,token,0,0),0);
assert.equal(solver.bsp_gather_read(world,token,50,3),0);
for (let i=0;i<50;i++) assert.equal(solver.bsp_gather_bind(world,token,i,ids[49-i]),1);
for (const count of [0,49,51]) assert.equal(solver.bsp_gather_read(world,token,count,3),0);
const ptr = solver.bsp_gather_read(world,token,50,3) >>> 0;
assert.ok(ptr);
const snapshot = () => Array.from(new Float32Array(solver.memory.buffer,ptr,150));
const initial = snapshot();
assert.deepEqual(initial,ids.slice().reverse().flatMap(id =>
  [0,1,2].map(axis=>solver.bsp_component(world,id,axis))));
assert.equal(solver.bsp_gather_bind(world,token,0,ids[0]),1);
assert.equal(solver.bsp_gather_bind(world,token,49,0xffffffff),0);
assert.equal(solver.bsp_gather_read(world,token,50,3),0);
assert.deepEqual(snapshot(),initial);
assert.equal(solver.bsp_gather_bind(world,token,49,ids[0]),1);
assert.equal(app.crowd_read(state,50,0,travel,50,2),0);
assert.equal(app.crowd_place(state,50,joints,2049),0);
for (let tick=0; tick<1200; tick++) {
  assert.equal(app.crowd_step(state,50,tick,travel,50),1);
  const distances = new Float32Array(app.memory.buffer,travel,50);
  const palette = new Float32Array(app.memory.buffer,joints,bytes/4);
  palette.fill(1);
  assert.equal(app.crowd_place(state,50,joints,2050),1);
  for (let i=0; i<50; i++) {
    const expected = (2+(i%10-4.5)*0.022)*(tick+1)/60;
    assert.ok(Math.abs(distances[i]-expected)<0.02);
    const shift = (distances[i]-(tick+1)/30)*0.21;
    for (let j=0; j<41; j++) {
      const base = (i*41+j)*12;
      assert.ok(Math.abs(palette[base+11]-1-shift)<0.00001);
      assert.equal(palette[base],1);
      assert.equal(palette[base+3],1);
      assert.ok(Math.abs(palette[base+7]-1)<0.01);
    }
  }
}
assert.equal(app.crowd_close(state,50),1);
assert.equal(app.crowd_close(state,50),0);
assert.equal(solver.bsp_gather_read(world,token,50,3),0);
assert.equal(solver.bsp_gather_status(world,token),0);
assert.equal(solver.bsp_gather_release(world,token),0);
assert.equal(app.crowd_step(state,50,0,travel,50),0);
assert.equal(app.crowd_read(state,50,0,travel,50,3),0);
assert.equal(BigInt.asUintN(64,solver.bsp_vectors(world,ids[0],ids[1],2)),0x7fc000007fc00000n);
for (const [p,n] of [[joints,bytes],[travel,200],[state,size]]) app.blood_free(p,n);
console.log("1,200 contact steps and 2,460,000 palette translations passed");
