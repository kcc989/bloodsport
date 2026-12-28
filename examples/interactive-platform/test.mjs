import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
async function load(file, imports = {}) {
  const {instance} = await WebAssembly.instantiate(await readFile(
    new URL("../../target/interactive-platform/web/" + file, import.meta.url)), imports);
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}
const solver = await load("solver.wasm");
const app = await load("scene.wasm", {env:solver});
assert.equal(app.launch_version(), 65536);
const ptr = app.blood_alloc(80, 16);
assert(ptr);
const frame = (ticks, jump = 0, width = 600, capacity = 1) =>
  app.launch_frame(ptr, 2, ptr + 16, capacity, width, 400, ticks, jump);
const center = () => new Float32Array(app.memory.buffer, ptr + 16, 6)[1] + 28;
assert.equal(app.launch_open(0, 0), -2);
assert.equal(app.launch_key(0, 1, 44, 1n), 3);
assert.equal(app.launch_key(1, 1, 44, 2n), 1);
assert.equal(app.launch_key(1, 4, 0, 3n), 0);
const samples = [];
for (let cycle = 0; cycle < 2; cycle++) {
  new Uint32Array(app.memory.buffer, ptr, 2).fill(0);
  assert.equal(app.launch_open(ptr, 2), 1);
  assert.equal(app.launch_open(ptr, 2), -1);
  assert.equal(frame(9), -1);
  assert.equal(frame(1, 0, 600, 0), -2);
  assert.equal(frame(0), 1);
  const start = center();
  assert.equal(frame(8, 0, 0), 0);
  assert.equal(frame(0), 1);
  assert.equal(center(), start);
  const trace = [];
  for (let i = 0; i < 210; i++) {
    assert.equal(frame(1, Number(i === 60)), 1);
    trace.push(center());
  }
  assert(trace[59] > 330 && trace[100] < 100 && trace[209] > 330);
  samples.push(trace);
  assert.equal(app.launch_close(ptr, 2), 1);
  assert.equal(app.launch_close(ptr, 2), -1);
  assert.equal(frame(1), -1);
}
assert.deepEqual(samples[0], samples[1]);

new Uint32Array(app.memory.buffer, ptr, 2).fill(0);
assert.equal(app.launch_open(ptr, 2), 1);
const batches = [];
for (let batch = 0; batch < 31; batch++) {
  const start = performance.now();
  for (let i = 0; i < 300; i++) {
    if (frame(1, Number(i % 100 === 0)) !== 1) throw Error("Frame rejected");
  }
  if (batch) batches.push((performance.now() - start) * 1000 / 300);
}
assert.equal(app.launch_close(ptr, 2), 1);
app.blood_free(ptr, 80);
batches.sort((a, b) => a - b);
console.log("Two matching 210-tick runs, boundary checks and cleanup passed");
console.log({node:process.version, median_us:batches[14], p95_us:batches[28]});
