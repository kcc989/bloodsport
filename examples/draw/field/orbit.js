import {commandDevice} from "./commands.js";
const output=document.querySelector("output");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [scene,common,transfer,...stages]=await Promise.all(
    ["orbit","bloom","shadow","bloom_extract","bloom_reduce","bloom_expand","bloom_grade"]
      .map(async name=>(await fetch(name+".wgsl")).text()));
  const sources=[scene,...stages.map((s,i)=>(i===3?transfer:"")+common+s)];
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const l=device.limits;
  if(l.maxTextureDimension2D<641 || l.maxSampledTexturesPerShaderStage<2 ||
     !l.maxSamplersPerShaderStage || !l.maxUniformBuffersPerShaderStage ||
     l.maxColorAttachmentBytesPerSample<8 || l.maxBindingsPerBindGroup<4)
    throw Error("Insufficient linear attachment or sampling limits");
  const context=document.querySelector("canvas").getContext("webgpu");
  const format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.tile_validate,sources,true);
  const ops=app.blood_alloc(768,16)>>>0,data=app.blood_alloc(32,16)>>>0;
  const gain=document.querySelector("#gain"),ev=document.querySelector("#ev"),chart=document.querySelector("#chart");
  let test=false,ready=false,closed=false;
  const plan=phase=>app.orbit_plan(ops,24,data,8,phase,+gain.value,+ev.value,+test);
  function close() {
    if(closed) return;
    closed=true;
    const released=!ready || (commands.submit(ops,plan(3),data,0,null) && commands.live===0);
    commands.close();
    if(ops) app.blood_free(ops,768);
    if(data) app.blood_free(data,32);
    context.unconfigure();
    device.destroy();
    if(!released) throw Error("Orbit release failed");
  }
  try {
    if(!ops || !data) throw Error("Missing command storage");
    const result=await commands.submitChecked(ops,plan(0),data,32,null);
    if(!result.ok) throw Error(result.message+JSON.stringify(result.diagnostics));
    ready=true;
    function draw(phase) {
      if(!commands.submit(ops,plan(phase),data,32,context.getCurrentTexture().createView(),641,361))
        throw Error("Orbit frame rejected");
      output.textContent=gain.value+"% bloom · "+ev.value+"% exposure · "+commands.live+" resources";
    }
    device.onuncapturederror=e=>{output.textContent=e.error.message;console.error(e.error);};
    window.addEventListener("pagehide",e=>{if(!e.persisted) close();});
    gain.oninput=ev.oninput=()=>draw(2);
    chart.onclick=()=>{test=!test;chart.setAttribute("aria-pressed",test);draw(1);};
    document.querySelector("#reset").onclick=()=>{
      test=false;chart.setAttribute("aria-pressed",false);
      gain.value=45;ev.value=100;draw(1);
    };
    draw(1);
    if(location.search==="?measure") {
      const samples={};
      for(const phase of [1,2,4]) {
        samples[phase]=[];
        for(let i=0;i<11;i++) {
          const t=performance.now();
          draw(phase);
          await device.queue.onSubmittedWorkDone();
          if(i) samples[phase].push(performance.now()-t);
        }
      }
      window.timings=samples;
    }
  } catch(error) {close();throw error;}
}
run().catch(error=>{output.textContent=error.message;console.error(error);});
