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
// Independent 2x2 reference for the power-of-two square fixtures.
function checkLevels(bytes,side) {
  const linear=x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4;
  const encode=x=>Math.round(255*(x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055));
  let offset=0;
  while(side>1) {
    let dst=offset+4*side*side;
    for(let y=0;y<side;y+=2) for(let x=0;x<side;x+=2) {
      const p=offset+4*(side*y+x);
      const ids=[p,p+4,p+side*4,p+side*4+4];
      const alpha=ids.reduce((sum,k)=>sum+bytes[k+3],0);
      assert.equal(bytes[dst+3],Math.round(alpha/4));
      for(let c=0;c<3;c++) {
        const sum=ids.reduce((s,k)=>s+linear(bytes[k+c]/255)*bytes[k+3],0);
        const value=bytes[dst+3]?encode(sum/alpha):0;
        assert.ok(Math.abs(bytes[dst+c]-value)<=1);
      }
      dst+=4;
    }
    offset+=4*side*side;
    side/=2;
  }
  assert.equal(offset+4,bytes.length);
}
for (const dir of process.argv.includes("--box")?["box"]:["png","jpeg"]) {
  const expected=readFileSync(dir+"/upload.bin");
  checkLevels(expected,dir==="box"?256:2);
  const file=block(readFileSync(dir+"/texture.bmas"));
  const dst=block(new Uint8Array(expected.length));
  assert.equal(api.mip_upload(...file,dst[0],dst[1]-1),0);
  assert.equal(api.mip_upload(...file,...dst),dir==="box"?9:2);
  assert.deepEqual(Buffer.from(api.memory.buffer,...dst),expected);
  console.log(dir,"native/WASM mip bytes matched",expected.length);
  api.blood_free(...file);
  api.blood_free(...dst);
}
