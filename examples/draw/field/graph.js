import {commandDevice} from "./commands.js";
const canvas=document.querySelector("canvas"),status=document.querySelector("output");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const shaders=await Promise.all(["quad","wash","weave","present"].map(async s=>(await fetch(s+".wgsl")).text()));
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const limits=device.limits;
  if (limits.maxTextureArrayLayers<6 || limits.maxSampledTexturesPerShaderStage<3 ||
      limits.maxColorAttachments<2 || !limits.maxDynamicUniformBuffersPerPipelineLayout ||
      limits.minUniformBufferOffsetAlignment>256 || !limits.maxStorageTexturesPerShaderStage)
    throw Error("Unsupported device");
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.tile_validate,shaders,true);
  const ops=app.blood_alloc(768,16)>>>0,data=app.blood_alloc(1112,16)>>>0;
  if (!ops || !data) throw Error("Allocation failed");
  new Uint8Array(app.memory.buffer,data,1112).fill(0);
  let load=true,swap=false;
  function submit(phase) {
    const n=app.graph_plan(ops,24,data,278,phase,load,swap);
    const view=phase===1?context.getCurrentTexture().createView():null;
    if (!n || !commands.submit(ops,n,data,phase===0?1112:0,view,512,320)) throw Error("Graph rejected");
    status.textContent=(load?"Depth loaded":"Depth cleared")+" · "+(swap?"Mint":"Coral")+" first";
  }
  device.onuncapturederror=e=>{status.textContent=e.error.message;console.error(e.error);};
  submit(0);
  submit(1);
  document.querySelector("#depth").onclick=()=>{load=!load;submit(1);};
  document.querySelector("#swap").onclick=()=>{swap=!swap;submit(1);};
  for (const button of document.querySelectorAll("[data-id]")) button.onclick=async()=>{
    try {
      const {rgba}=await commands.read(Number(button.dataset.id),256*160*4);
      const a=document.createElement("a");
      a.href=URL.createObjectURL(new Blob([rgba]));
      a.download=button.textContent.toLowerCase()+".rgba";
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    } catch(error) {status.textContent=error.message;}
  };
  let released=false;
  window.addEventListener("pagehide",e=>{
    if (e.persisted || released) return;
    released=true;
    submit(2);
    if (commands.live!==0) throw Error("Live graph resources after disposal");
    commands.close();
    app.blood_free(ops,768);
    app.blood_free(data,1112);
    device.destroy();
  });
}
run().catch(error=>{status.textContent=error.message;console.error(error);});
