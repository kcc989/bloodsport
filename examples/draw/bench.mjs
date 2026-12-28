// Measures the CPU-side WASM call and packet write only.
import {readFileSync} from "node:fs";
const wasm = readFileSync(new URL("../../target/draw/web/draw.wasm", import.meta.url));
const {instance} = await WebAssembly.instantiate(wasm);
const app = instance.exports;
app.__wasm_call_ctors?.();
const pointer = app.blood_alloc(64, 16) >>> 0;
if (!pointer) throw Error("allocation failed");
const samples = [];
for (let i = 0; i < 110; ++i) {
  const start = process.hrtime.bigint();
  for (let j = 0; j < 10000; ++j) {
    if (app.draw_frame(pointer, 1, 640, 400, j % 640, 200) !== 1)
      throw Error("frame rejected");
  }
  if (i >= 10) samples.push(Number(process.hrtime.bigint() - start) / 10000);
}
app.blood_free(pointer, 64);
samples.sort((a, b) => a - b);
console.log("ns/call by batch", {p50: samples[49], p95: samples[94], p99: samples[98]});
