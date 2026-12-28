// Run the same portable reader in a WASM host without filesystem imports.
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
const {instance} = await WebAssembly.instantiate(readFileSync("reader.wasm"));
const api = instance.exports;
api.__wasm_call_ctors?.();
const block = data => {
  const p = api.blood_alloc(data.length,16) >>> 0;
  assert.ok(p);
  new Uint8Array(api.memory.buffer,p,data.length).set(data);
  return [p,data.length];
};
for (const [image,dir] of [["alpha.png","png"],["white.jpg","jpeg"]]) {
  const src = block(readFileSync(image));
  const meta = block(readFileSync(dir+"/manifest.json"));
  const data = block(readFileSync(dir+"/texture.bmas"));
  const out = block(new Uint8Array(8));
  const verify = () => api.verify_bmas(...src,...meta,...data,out[0],2);
  assert.equal(verify(),1);
  assert.deepEqual([...new Uint32Array(api.memory.buffer,out[0],2)],[2,2]);
  new Uint8Array(api.memory.buffer)[data[0]+64] ^= 1;
  assert.equal(verify(),0);
  for (const pair of [src,meta,data,out]) api.blood_free(...pair);
}
console.log("WASM texture manifests verified and corrupt payloads rejected");
