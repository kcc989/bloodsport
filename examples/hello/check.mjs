import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const { instance } = await WebAssembly.instantiate(readFileSync(process.argv[2]));
const api = instance.exports;
api.__wasm_call_ctors?.();
assert.equal(api.bs_phase_abi() >>> 16, 1);
api.bs_phase(0, 0);
const frames = Float32Array.of(-10, 0, 15, 60, 80);
const ptr = api.blood_alloc(frames.byteLength, 16) >>> 0;
assert.ok(ptr);
try {
    new Float32Array(api.memory.buffer, ptr, frames.length).set(frames);
    api.bs_phase(ptr, frames.length);
    const phases = new Float32Array(api.memory.buffer, ptr, frames.length);
    assert.deepEqual([...phases], [0, 0, 0.25, 1, 1]);
    console.log("WASM frame buffer passed", [...phases]);
} finally {
    api.blood_free(ptr, frames.byteLength);
}
