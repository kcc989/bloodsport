// Time the example's bounded replay path. No wall-clock pass threshold.
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";

const {instance:{exports:app}} = await WebAssembly.instantiate(readFileSync("public/runner.wasm"));
const bytes = 128 + 16400, ptr = app.blood_alloc(bytes,16) >>> 0, log = ptr + 128;
assert(ptr);
assert.equal(app.bs_runner_pad(ptr,104,4095,16384,0),1);
assert.equal(app.bs_runner_begin(log,16400),16);
for (let i=0;i<512;i++) {
  // Start claims device 42. Alternate between the inclusive cutoff and zero.
  const used = app.bs_runner_event(log,16400,1,i ? 14 : 15,i ? 0 : 9,i%2 ? 18432 : 0,42n,BigInt(i));
  assert.equal(used,48+i*32);
}
const score = () => app.bs_runner_score(ptr,104,log,16400,1);
for (let i=0;i<20;i++) assert.equal(score(),256);
let total=0;
const start=performance.now();
for (let i=0;i<200;i++) total+=score();
const mean=(performance.now()-start)/200;
assert.equal(total,51200);
console.log(process.version,"WASM, 512 events, 200 replays, mean",mean.toFixed(4),"ms/replay");
app.blood_free(ptr,bytes);
