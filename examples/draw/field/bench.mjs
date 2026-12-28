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
run(0,0);
const ns=[];
for (let i=0;i<110;i++) {
  const start=performance.now();
  for (let j=0;j<1000;j++) run(1,j%640);
  if (i>=10) ns.push((performance.now()-start)*1000);
}
ns.sort((a,b)=>a-b);
console.log(process.version,"batch mean ns/frame", {p50:ns[49],p95:ns[94],p99:ns[98]});
run(2,0);
w.blood_free(data,16);
w.blood_free(ops,288);
w.blood_free(table,2048);
