// Measure Blood planning and preflight only. No WebGPU or driver calls here.
import {readFile} from "node:fs/promises";
const bytes=await readFile(new URL("../../../target/field/web/field.wasm",import.meta.url));
const {instance}=await WebAssembly.instantiate(bytes);
const w=instance.exports;
w.__wasm_call_ctors?.();
const table=w.blood_alloc(2048,16),ops=w.blood_alloc(288,16),data=w.blood_alloc(16,16);
new Uint8Array(w.memory.buffer,table,2048).fill(0);
function run(phase,x) {
  const n=w.field_plan(ops,9,data,4,phase,0,x,100);
  if (!w.field_validate(table,64,ops,n,16,2)) throw Error("Invalid command list");
}
function measure(label,frame) {
  frame(0,0);
  const ns=[];
  for (let i=0;i<110;i++) {
    const start=performance.now();
    for (let j=0;j<1000;j++) frame(1,j%640);
    if (i>=10) ns.push((performance.now()-start)*1000);
  }
  ns.sort((a,b)=>a-b);
  console.log(process.version,label,"batch mean ns/frame",{p50:ns[49],p95:ns[94],p99:ns[98]});
  frame(2,0);
}
measure("field",run);
w.blood_free(data,16);
w.blood_free(ops,288);
w.blood_free(table,2048);

const slots=w.blood_alloc(2048,16),commands=w.blood_alloc(544,16),payload=w.blood_alloc(224,16);
new Uint8Array(w.memory.buffer,slots,2048).fill(0);
function tiles(phase,shift) {
  const n=w.tile_plan(commands,17,payload,56,phase,1,shift);
  if (!w.tile_validate(slots,64,commands,n,payload,224,2)) throw Error("Invalid indexed batch");
}
measure("tiles",tiles);
w.blood_free(payload,224);
w.blood_free(commands,544);
w.blood_free(slots,2048);

const resources=w.blood_alloc(2048,16),passes=w.blood_alloc(768,16),colors=w.blood_alloc(1088,16);
new Uint8Array(w.memory.buffer,resources,2048).fill(0);
new Uint8Array(w.memory.buffer,colors,1088).fill(0);
function graph(phase,index) {
  const n=w.graph_plan(passes,24,colors,272,phase,index&1,(index>>1)&1);
  if (!w.tile_validate(resources,64,passes,n,colors,phase===0?1088:0,4)) throw Error("Invalid graph");
}
measure("graph",graph);
w.blood_free(colors,1088);
w.blood_free(passes,768);
w.blood_free(resources,2048);

const pool=w.blood_alloc(2048,16),records=w.blood_alloc(896,16),mips=w.blood_alloc(160,16);
new Uint8Array(w.memory.buffer,pool,2048).fill(0);
new Uint8Array(w.memory.buffer,mips,160).fill(0);
function press(phase,index) {
  const n=w.press_plan(records,28,mips,40,phase,index%3,index&1);
  if (!w.tile_validate(pool,64,records,n,mips,phase===0?160:phase===1?4:0,3)) throw Error("Invalid transfers");
}
measure("press",press);
w.blood_free(mips,160);
w.blood_free(records,896);
w.blood_free(pool,2048);
