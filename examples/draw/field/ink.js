import {commandDevice} from "./commands.js";
const status=document.querySelector("output");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [scene,outline,transfer,encode]=await Promise.all(
    ["beacon","outline","shadow","encode"].map(async name=>(await fetch(name+".wgsl")).text()));
  const sources=[scene,outline,transfer+encode];
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const l=device.limits;
  if(l.maxTextureDimension2D<640 || l.maxSampledTexturesPerShaderStage<2 ||
     !l.maxUniformBuffersPerShaderStage || l.maxColorAttachmentBytesPerSample<8 ||
     l.maxBindingsPerBindGroup<3 || l.maxStorageBufferBindingSize<4096) {
    device.destroy();
    throw Error("Insufficient target or geometry limits");
  }
  const context=document.querySelector("canvas").getContext("webgpu");
  const format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.tile_validate,sources,true);
  const ops=app.blood_alloc(768,16)>>>0,data=app.blood_alloc(4160,16)>>>0;
  const angle=document.querySelector("#angle"),radius=document.querySelector("#radius"),mode=document.querySelector("#mode");
  let ready=false,closed=false;
  const plan=phase=>app.ink_plan(ops,24,data,1040,phase,+angle.value,+radius.value,+mode.value,0);
  function close() {
    if(closed) return;
    closed=true;
    const released=!ready || (commands.submit(ops,plan(4),data,0,null) && commands.live===0);
    commands.close();
    if(ops) app.blood_free(ops,768);
    if(data) app.blood_free(data,4160);
    context.unconfigure();
    device.destroy();
    if(!released) throw Error("Outline release failed");
  }
  try {
    if(!ops || !data) throw Error("Missing command storage");
    const result=await commands.submitChecked(ops,plan(0),data,4160,null);
    if(!result.ok) throw Error(result.message+JSON.stringify(result.diagnostics));
    ready=true;
    function draw(phase) {
      if(!commands.submit(ops,plan(phase),data,4160,context.getCurrentTexture().createView(),640,384))
        throw Error("Outline frame rejected");
      status.textContent=angle.value+"° · "+radius.value+" px · "+commands.live+" resources";
    }
    device.onuncapturederror=e=>{status.textContent=e.error.message;console.error(e.error);};
    window.addEventListener("pagehide",e=>{if(!e.persisted) close();});
    mode.onchange=radius.oninput=()=>draw(2);
    angle.oninput=()=>draw(1);
    document.querySelector("#reset").onclick=()=>{
      angle.value=32;radius.value=2;mode.value=1;draw(1);
    };
    draw(1);
    if(location.search==="?measure") {
      const samples=[];
      document.querySelector("main").inert=true;
      for(const [r,m] of [[2,1],[2,0],[1,1],[4,1]]) {
        radius.value=r;mode.value=m;
        const batch=[];
        for(let i=0;i<11;i++) {
          const start=performance.now();
          draw(2);
          await device.queue.onSubmittedWorkDone();
          if(i) batch.push(performance.now()-start);
        }
        samples.push(batch);
      }
      document.querySelector("main").inert=false;
      document.querySelector("#reset").click();
      window.timings=samples;
    }
  } catch(error) {close();throw error;}
}
run().catch(error=>{status.textContent=error.message;console.error(error);});
