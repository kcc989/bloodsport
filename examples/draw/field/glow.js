import {commandDevice} from "./commands.js";
const output=document.querySelector("output");
async function run() {
  const params=new URLSearchParams(location.search);
  const level=Number(params.get("levels")??3);
  if(![1,2,3].includes(level)) throw Error("Choose one through three levels");
  document.querySelectorAll("nav a")[level-1].setAttribute("aria-current","page");
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [caster,shadow,decal,silk,particles,grade,meter,common,...stages]=await Promise.all(
    ["caster","shadow","decal","silk","particles","glow","meter","bloom",
     "bloom_extract","bloom_reduce","bloom_expand","bloom_linear"].map(async name=>(await fetch(name+".wgsl")).text()));
  const sources=[caster,shadow+decal+silk,particles,shadow+grade,...stages.map(s=>common+s),meter];
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const l=device.limits;
  if(l.maxTextureDimension2D<512 || l.maxSampledTexturesPerShaderStage<2 ||
     !l.maxSamplersPerShaderStage || !l.maxUniformBuffersPerShaderStage ||
     l.maxColorAttachmentBytesPerSample<8 || l.maxBindingsPerBindGroup<4 ||
     l.maxComputeInvocationsPerWorkgroup<128 || l.maxComputeWorkgroupSizeX<128 ||
     l.maxComputeWorkgroupStorageSize<512 || l.maxStorageBuffersPerShaderStage<3 ||
     l.maxStorageBufferBindingSize<2621440) {
    device.destroy();
    throw Error("Insufficient attachment, particle or HDR capture limits");
  }
  const context=document.querySelector("canvas").getContext("webgpu");
  const format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.tile_validate,sources,true);
  const ops=app.blood_alloc(2048,16)>>>0,data=app.blood_alloc(8272,16)>>>0;
  const gain=document.querySelector("#gain"),ev=document.querySelector("#ev"),clock=document.querySelector("#time");
  const main=document.querySelector("main");
  let ready=false,closed=false;
  const plan=phase=>app.glow_plan(ops,64,data,2068,phase,level,+clock.value,+gain.value,+ev.value);
  function close() {
    if(closed) return;
    closed=true;
    const released=!ready || (commands.submit(ops,plan(4),data,0,null) && commands.live===0);
    commands.close();
    if(ops) app.blood_free(ops,2048);
    if(data) app.blood_free(data,8272);
    context.unconfigure();
    device.destroy();
    if(!released) throw Error("Glow release failed");
  }
  try {
    if(!ops || !data) throw Error("Missing command storage");
    const result=await commands.submitChecked(ops,plan(0),data,8272,null);
    if(!result.ok) throw Error(result.message+JSON.stringify(result.diagnostics));
    ready=true;
    function draw(phase) {
      if(!commands.submit(ops,plan(phase),data,8272,context.getCurrentTexture().createView(),512,320))
        throw Error("Glow frame rejected");
      output.textContent=clock.value+" ms · "+gain.value+"% bloom · "+ev.value+"% exposure · "+commands.live+" resources";
    }
    device.onuncapturederror=e=>{output.textContent=e.error.message;console.error(e.error);};
    window.addEventListener("pagehide",e=>{if(!e.persisted) close();});
    gain.oninput=ev.oninput=()=>draw(2);
    clock.oninput=()=>draw(1);
    document.querySelector("#reset").onclick=()=>{
      gain.value=55;ev.value=100;clock.value=1100;draw(1);
    };
    document.querySelector("#save").onclick=async()=>{
      main.inert=true;
      try {
        if(!commands.submit(ops,plan(3),data,8272,null)) throw Error("Meter rejected");
        const bytes=await commands.readBuffer(25,0,2621440,2621440);
        const a=document.createElement("a");
        a.href=URL.createObjectURL(new Blob([bytes]));
        a.download="glow.pairs";
        a.click();
        setTimeout(()=>URL.revokeObjectURL(a.href),1000);
      } finally {main.inert=false;}
    };
    draw(1);
    if(params.has("measure")) {
      main.inert=true;
      clock.value=1550;
      draw(1);
      const samples=[];
      for(let i=0;i<11;i++) {
        const start=performance.now();
        draw(5);
        await device.queue.onSubmittedWorkDone();
        if(i) samples.push(performance.now()-start);
      }
      document.querySelector("#reset").click();
      main.inert=false;
      window.timings=samples;
    }
  } catch(error) {close();throw error;}
}
run().catch(error=>{output.textContent=error.message;console.error(error);});
