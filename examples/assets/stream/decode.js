import {startSelected} from "./host.js";

export async function instantiate(module) {
  const instance = await WebAssembly.instantiate(module);
  instance.exports.__wasm_call_ctors?.();
  return instance;
}

// Call serially and discard the entire instance on failure.
export async function decodeFiles(instance,files,compressed,verify,phase) {
  if (files.length !== 5) throw Error("expected five records");
  const wasm = instance.exports;
  const alloc = size => {
    const ptr = wasm.blood_alloc(size,16) >>> 0;
    if (!ptr) throw Error("WASM allocation failed");
    return [ptr,size];
  };
  const free = ([ptr,size]) => wasm.blood_free(ptr,size);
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
  phase("decode");
  const n = 10280, m = 61440;
  const v = alloc(n*64), ix = alloc(m*4), color = alloc(256);
  const decode = () => wasm.draw_cooked(compressed ? 1 : 0,...inputs.flat(),v[0],n*2,ix[0],m,color[0],256);
  const flip = () => new Uint8Array(wasm.memory.buffer)[inputs[4][0]+68] ^= 1;
  if (verify) {
    flip();
    if (decode()) throw Error("accepted corrupt texture");
    flip();
  }
  if (!decode()) throw Error("decode failed");
  inputs.forEach(free);

  // Copy only the initialized outputs. Never transfer the module's memory.
  const copy = ([ptr,size]) => wasm.memory.buffer.slice(ptr,ptr+size);
  const buffers = [v,ix,color].map(copy);
  [v,ix,color].forEach(free);
  return {buffers,chunks,read:loaded-start,decodePack:performance.now()-loaded,
          wasmBytes:wasm.memory.buffer.byteLength};
}
