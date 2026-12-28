import {startSelected} from "./host.js";
import {meshTarget} from "./mesh.js";

export async function prepare(files, canvas, verify) {
  const {instance} = await WebAssembly.instantiateStreaming(fetch("scene.wasm"));
  const wasm = instance.exports;
  wasm.__wasm_call_ctors?.();
  const alloc = size => {
    const ptr = wasm.blood_alloc(size,16) >>> 0;
    if (!ptr) throw Error("WASM allocation failed");
    return [ptr,size];
  };
  const free = ([ptr,size]) => wasm.blood_free(ptr,size);
  const probe = startSelected(files[1],2097152);
  if ((await probe.next()).status !== 65536) throw Error("first chunk");
  const pending = probe.next();
  probe.cancel();
  if ((await pending).status !== -8) throw Error("in-flight cancel");
  probe.close();

  const adapter = await navigator.gpu.requestAdapter();
  const device = await adapter.requestDevice();
  const code = await (await fetch("mesh.wgsl")).text();
  const start = performance.now();
  const inputs = [];
  let chunks = 0;
  for (const [i,file] of Array.from(files).entries()) {
    const limit = [4096,2097152,2097152,4096,320][i];
    if (!limit || file.size > limit || !file.size) throw Error("input size");
    const source = startSelected(file,limit);
    const buffer = alloc(file.size);
    inputs.push(buffer);
    let offset = 0;
    try {
      for (;;) {
        const {status,bytes} = await source.next();
        if (status === 0) break;
        if (status < 0 || status > 65536 || offset + status > file.size)
          throw Error("platform read failed");
        new Uint8Array(wasm.memory.buffer,buffer[0]+offset,status).set(bytes);
        offset += status;
        chunks++;
      }
      if (offset !== file.size) throw Error("short read");
    } finally { source.close(); }
  }
  const loaded = performance.now();
  const n = 10280, m = 61440;
  const v = alloc(n*64), ix = alloc(m*4), color = alloc(256);
  const decode = () => wasm.draw_cooked(...inputs.flat(),v[0],n*2,ix[0],m,color[0],256);
  const flip = () => new Uint8Array(wasm.memory.buffer)[inputs[4][0]+68] ^= 1;
  if (verify) {
    flip();
    if (decode()) throw Error("accepted corrupt texture");
    flip();
  }
  if (!decode()) throw Error("decode failed");
  inputs.forEach(free);
  const decoded = performance.now();

  const indices = new Uint32Array(wasm.memory.buffer,ix[0],m);
  const rgba = new Uint8Array(wasm.memory.buffer,color[0],256);
  const material = {width:64,height:1,tint:new Float32Array([1,1,1,1])};
  const targets = [];
  const camera = new Float32Array([1,0,0,2, 0,1,0,3, 0,0,-1,0.1, 0,0,5,30]);
  window.draw = async i => {
    if (!targets[i].submit(900,600,camera)) throw Error("submit");
    await device.queue.onSubmittedWorkDone();
  };
  let firstComplete;
  for (let i=0;i<2;i++) {
    const vertices = new Float32Array(wasm.memory.buffer,v[0]+i*n*32,n*8);
    targets.push(await meshTarget(canvas,device,code,{vertices,indices,rgba,material}));
    if (!i) await window.draw(0);
    if (!i) firstComplete = performance.now();
  }
  const metrics = {read:loaded-start, decodePack:decoded-loaded, firstDraw:firstComplete-start,
                   wasmBytes:wasm.memory.buffer.byteLength};
  let maxError = 0;
  for (const [name,data] of [["indices",indices],["rgba",rgba]]) {
    const expected = new Uint8Array(await (await fetch(name+".bin")).arrayBuffer());
    const actual = new Uint8Array(data.buffer,data.byteOffset,data.byteLength);
    if (expected.length !== actual.length || !expected.every((x,i) => x === actual[i]))
      throw Error("native mismatch "+name);
  }
  for (const [i,name] of ["bend","reverse"].entries()) {
    const vertices = new Float32Array(wasm.memory.buffer,v[0]+i*n*32,n*8);
    const expected = new Float32Array(await (await fetch(name+".bin")).arrayBuffer());
    if (expected.length !== vertices.length) throw Error("vertex count");
    vertices.forEach((x,j) => { maxError = Math.max(maxError,Math.abs(x-expected[j])); });
    if (!(maxError < 0.00001)) throw Error("vertex error "+maxError);
  }
  [v,ix,color].forEach(free);
  window.release = () => { targets.forEach(t => t.close()); device.destroy(); };
  return {chunks,maxError,adapter:adapter.info.architecture,metrics};
}
