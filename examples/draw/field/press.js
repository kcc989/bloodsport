import {commandDevice} from "./commands.js";
const canvas=document.querySelector("canvas"),status=document.querySelector("output");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const shaders=await Promise.all(["press","stamp","copy"].map(async s=>(await fetch(s+".wgsl")).text()));
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const limits=device.limits;
  if (limits.maxTextureArrayLayers<3 || limits.maxSampledTexturesPerShaderStage<3 ||
      limits.maxDynamicUniformBuffersPerPipelineLayout<2 ||
      limits.minUniformBufferOffsetAlignment>256)
    throw Error("Unsupported device");
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.tile_validate,shaders,true);
  const ops=app.blood_alloc(896,16)>>>0,data=app.blood_alloc(320,16)>>>0;
  if (!ops || !data) throw Error("Allocation failed");
  new Uint8Array(app.memory.buffer,data,320).fill(0);
  let mip=0,mask=true;
  function submit(phase) {
    const n=app.press_plan(ops,28,data,80,phase,mip,mask);
    const view=phase===1?context.getCurrentTexture().createView():null;
    if (!n || !commands.submit(ops,n,data,phase===0?320:phase===1?4:0,view,512,320)) throw Error("Graph rejected");
    status.textContent="Mip "+mip+" · "+(mask?"Inside":"Outside");
  }
  device.onuncapturederror=e=>{status.textContent=e.error.message;console.error(e.error);};
  submit(0);
  submit(1);
  document.querySelector("#mip").onclick=()=>{mip=(mip+1)%3;submit(1);};
  document.querySelector("#stencil").onclick=()=>{mask=!mask;submit(1);};
  for (const button of document.querySelectorAll("[data-id]")) button.onclick=async()=>{
    try {
      const id=Number(button.dataset.id);
      const bytes=id===19?(await commands.read(id,512*320*4)).rgba:
        await commands.readBuffer(id,0,id===3?64:1024,1024);
      const a=document.createElement("a");
      a.href=URL.createObjectURL(new Blob([bytes]));
      a.download=button.textContent.toLowerCase()+(id===19?".rgba":".bin");
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    } catch(error) {status.textContent=error.message;}
  };
  window.addEventListener("pagehide",e=>{
    if (e.persisted) return;
    submit(2);
    commands.close();
    app.blood_free(ops,896);
    app.blood_free(data,320);
    device.destroy();
  });
}
run().catch(error=>{status.textContent=error.message;console.error(error);});
