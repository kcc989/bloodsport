import {commandDevice} from "./commands.js";
const canvas=document.querySelector("canvas"),status=document.querySelector("output");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const shaders=await Promise.all(["tiles","surface"].map(async s=>(await fetch(s+".wgsl")).text()));
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const limits=device.limits;
  if (!app.tile_support(limits.maxBindGroups,limits.maxStorageTexturesPerShaderStage,
      limits.maxTextureDimension2D,limits.maxComputeInvocationsPerWorkgroup)) throw Error("Unsupported device");
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.tile_validate,shaders,true);
  const ops=app.blood_alloc(544,16)>>>0,data=app.blood_alloc(224,16)>>>0;
  if (!ops || !data) throw Error("Allocation failed");
  let depth=true,shift=0;
  function submit(phase) {
    const n=app.tile_plan(ops,17,data,56,phase,depth,shift);
    if (!n || !commands.submit(ops,n,data,224,phase===1?context.getCurrentTexture().createView():null,640,384))
      throw Error("Batch rejected");
    status.textContent=(depth?"Depth on":"Depth off")+" · Shift "+shift+" · "+commands.live+" resources";
  }
  device.onuncapturederror=e=>{status.textContent=e.error.message;console.error(e.error);};
  submit(0);
  submit(1);
  canvas.onclick=e=>{shift=Math.floor(e.offsetX*640/canvas.clientWidth)%128;submit(1);};
  document.querySelector("#depth").onclick=()=>{depth=!depth;submit(1);};
  document.querySelector("#save").onclick=async()=>{
    try {
      const {rgba}=await commands.read(3,32768);
      const a=document.createElement("a");
      a.href=URL.createObjectURL(new Blob([rgba]));
      a.download="tiles-127x64.rgba";
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    } catch(error) {status.textContent=error.message;}
  };
  window.addEventListener("pagehide",e=>{
    if (e.persisted) return;
    submit(2);
    commands.close();
    app.blood_free(ops,544);
    app.blood_free(data,224);
    device.destroy();
  });
}
run().catch(error=>{status.textContent=error.message;console.error(error);});
