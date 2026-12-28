import {commandDevice} from "./commands.js";
const canvas=document.querySelector("canvas"), status=document.querySelector("output");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const shaders=await Promise.all(["field","palette"].map(async s=>(await fetch(s+".wgsl")).text()));
  const adapter=await navigator.gpu.requestAdapter(), device=await adapter.requestDevice();
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.field_validate,shaders);
  const ops=app.blood_alloc(288,16)>>>0, data=app.blood_alloc(16,16)>>>0;
  if (!ops || !data) throw Error("Allocation failed");
  let x=140,y=100,generation=0;
  function issue(phase,g=generation) {
    const n=app.field_plan(ops,9,data,4,phase,g,x,y);
    return n && commands.submit(ops,n,data,16,phase===1 ? context.getCurrentTexture().createView() : null);
  }
  function draw() {
    if (!issue(1)) throw Error("Frame rejected");
    status.textContent="Generation "+generation+" · "+commands.live+" resources · "+x+", "+y;
  }
  function release() {
    if (!commands.live) return;
    if (!issue(2) || commands.live || issue(2)) throw Error("Release failed");
    generation++;
    status.textContent="Released · 0 resources";
    canvas.style.visibility="hidden";
  }
  function rebuild() {
    release();
    canvas.style.visibility="visible";
    if (!issue(0) || issue(3) || commands.live!==8 || (generation && issue(3,generation-1)))
      throw Error("Setup failed");
    draw();
  }
  device.onuncapturederror=e=>{status.textContent=e.error.message; console.error(e.error);};
  canvas.onclick=e=>{
    x=Math.min(639,Math.floor(e.offsetX*640/canvas.clientWidth));
    y=Math.min(383,Math.floor(e.offsetY*384/canvas.clientHeight));
    draw();
  };
  document.querySelector("#rebuild").onclick=rebuild;
  document.querySelector("#release").onclick=release;
  window.addEventListener("pagehide",e=>{
    if (e.persisted) return;
    commands.close();
    app.blood_free(ops,288);
    app.blood_free(data,16);
    device.destroy();
  });
  rebuild();
}
run().catch(error=>{status.textContent=error.message; console.error(error);});
