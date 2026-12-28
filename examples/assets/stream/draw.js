import {startSelected} from "./host.js";
import {meshTarget} from "./mesh.js";

import {decodeFiles,instantiate} from "./decode.js";
import {decodeQueue} from "./queue.js";

export async function prepare(files, canvas, verify, mode) {
  const compressed = mode !== "raw";
  const module = await WebAssembly.compileStreaming(fetch("scene.wasm"));
  const probe = startSelected(files[1],2097152);
  if ((await probe.next()).status !== 65536) throw Error("first chunk");
  const pending = probe.next();
  probe.cancel();
  if ((await pending).status !== -8) throw Error("in-flight cancel");
  probe.close();

  const adapter = await navigator.gpu.requestAdapter();
  const device = await adapter.requestDevice();
  const code = await (await fetch("mesh.wgsl")).text();
  const queue = decodeQueue(module);
  if (mode === "warm") await queue.load(files).result;
  const start = performance.now();
  const frames = [];
  const tick = () => {
    frames.push(performance.now());
    timer = requestAnimationFrame(tick);
  };
  let timer = requestAnimationFrame(tick);
  let result;
  try {
    result = (mode === "worker" || mode === "warm") ? await queue.load(files).result :
        await decodeFiles(await instantiate(module),files,compressed,verify,() => {});
  } finally {
    cancelAnimationFrame(timer);
    queue.close();
  }
  const ready = performance.now();
  if (mode === "warm" && result.run !== 2) throw Error("warm worker was recycled");
  const stamps = [start,...frames,ready];
  let maxGap = 0;
  for (let i=1;i<stamps.length;i++) maxGap = Math.max(maxGap,stamps[i]-stamps[i-1]);
  const {buffers,chunks,read,decodePack,wasmBytes} = result;
  const n = 10280;
  const indices = new Uint32Array(buffers[1]);
  const rgba = new Uint8Array(buffers[2]);
  const material = {width:64,height:1,tint:new Float32Array([1,1,1,1])};
  const targets = [];
  const camera = new Float32Array([1,0,0,2, 0,1,0,3, 0,0,-1,0.1, 0,0,5,30]);
  window.draw = async i => {
    if (!targets[i].submit(900,600,camera)) throw Error("submit");
    await device.queue.onSubmittedWorkDone();
  };
  let firstComplete;
  for (let i=0;i<2;i++) {
    const vertices = new Float32Array(buffers[0],i*n*32,n*8);
    targets.push(await meshTarget(canvas,device,code,{vertices,indices,rgba,material}));
    if (!i) await window.draw(0);
    if (!i) firstComplete = performance.now();
  }
  const metrics = {read,decodePack,wasmBytes,ready:ready-start,firstDraw:firstComplete-start,
                   callbacks:frames.length,maxGap};
  let maxError = 0;
  for (const [name,data] of [["indices",indices],["rgba",rgba]]) {
    const expected = new Uint8Array(await (await fetch(name+".bin")).arrayBuffer());
    const actual = new Uint8Array(data.buffer,data.byteOffset,data.byteLength);
    if (expected.length !== actual.length || !expected.every((x,i) => x === actual[i]))
      throw Error("native mismatch "+name);
  }
  for (const [i,name] of ["bend","reverse"].entries()) {
    const vertices = new Float32Array(buffers[0],i*n*32,n*8);
    const expected = new Float32Array(await (await fetch(name+".bin")).arrayBuffer());
    if (expected.length !== vertices.length) throw Error("vertex count");
    vertices.forEach((x,j) => { maxError = Math.max(maxError,Math.abs(x-expected[j])); });
    if (!(maxError < 0.00001)) throw Error("vertex error "+maxError);
  }
  window.release = () => { targets.forEach(t => t.close()); device.destroy(); };
  return {chunks,maxError,adapter:adapter.info.architecture,metrics};
}
