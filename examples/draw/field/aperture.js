import {commandDevice} from "./commands.js";
const canvas=document.querySelector("canvas"),status=document.querySelector("output");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const shaders=await Promise.all(["prepare","compact","halo","spark"].map(async name=>(await fetch(name+".wgsl")).text()));
  const adapter=await navigator.gpu.requestAdapter();
  const bc=adapter.features.has("texture-compression-bc") && !new URLSearchParams(location.search).has("rgba");
  const device=await adapter.requestDevice({requiredFeatures:bc?["texture-compression-bc"]:[]});
  const l=device.limits;
  if (l.maxTextureDimension2D<512 || l.maxStorageBuffersPerShaderStage<3 ||
      l.maxComputeInvocationsPerWorkgroup<64 || l.maxComputeWorkgroupSizeX<64 ||
      l.maxBufferSize<40960 || l.maxStorageBufferBindingSize<40960 || l.maxBindingsPerBindGroup<4)
    throw Error("Insufficient compute or storage limits");
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.tile_validate,shaders,true);
  const ops=app.blood_alloc(768,16)>>>0,data=app.blood_alloc(10496,16)>>>0;
  if (!ops || !data || !app.dust_seed(data,2624,73)) throw Error("No candidate stream");
  let x=256,y=160,tick=0,all=false,released=false;
  const count=document.querySelector("#count");
  const plan=phase=>app.dust_plan(ops,24,data,2624,phase,x,y,all?640:124,tick,+count.value,commands.capabilities.bc1);
  const setup=await commands.submitChecked(ops,plan(0),data,10496,null);
  if (!setup.ok) throw Error(setup.stage+" — "+setup.message);
  function frame() {
    const view=context.getCurrentTexture().createView();
    if (!commands.submit(ops,plan(1),data,32,view,512,320)) throw Error("Indirect frame rejected");
    status.textContent=[bc?"BC1":"RGBA",x+","+y,"Step "+tick,count.value,commands.live+" resources"].join(" · ");
  }
  device.onuncapturederror=e=>{status.textContent=e.error.message;console.error(e.error);};
  canvas.onclick=e=>{
    x=Math.min(511,Math.max(0,Math.floor(e.offsetX*512/canvas.clientWidth)));
    y=Math.min(319,Math.max(0,Math.floor(e.offsetY*320/canvas.clientHeight)));
    all=false;
    frame();
  };
  count.onchange=frame;
  document.querySelector("#step").onclick=()=>{tick=(tick+1)%256;frame();};
  document.querySelector("#all").onclick=()=>{all=true;x=256;y=160;frame();};
  document.querySelector("#save").onclick=async e=>{
    const button=e.currentTarget;
    button.disabled=true;
    // Two explicit reads, serialized by the device. Freeze control inputs
    // until both records from this frame have been submitted.
    document.querySelector("main").inert=true;
    try {
      const dispatch=await commands.readBuffer(4,0,12,12);
      const draws=await commands.readBuffer(5,0,36,36);
      const a=document.createElement("a");
      a.href=URL.createObjectURL(new Blob([dispatch,draws]));
      a.download="aperture.args";
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    } finally {
      button.disabled=false;
      document.querySelector("main").inert=false;
    }
  };
  window.addEventListener("pagehide",e=>{
    if (e.persisted || released) return;
    released=true;
    if (!commands.submit(ops,plan(2),data,0,null) || commands.live) throw Error("Indirect teardown");
    commands.close();
    app.blood_free(ops,768);
    app.blood_free(data,10496);
    device.destroy();
  });
  frame();
}
run().catch(error=>{status.textContent=error.message;console.error(error);});
