import {commandDevice} from "./commands.js";
const canvas=document.querySelector("canvas"),status=document.querySelector("output");
const sun=document.querySelector("#sun");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [caster,shadow,terrace,copy]=await Promise.all(["caster","shadow","terrace","copy"].map(async s=>(await fetch(s+".wgsl")).text()));
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const l=device.limits;
  if (l.maxTextureDimension2D<512 || l.maxSampledTexturesPerShaderStage<2 ||
      !l.maxSamplersPerShaderStage || !l.maxUniformBuffersPerShaderStage ||
      !l.maxDynamicUniformBuffersPerPipelineLayout || l.minUniformBufferOffsetAlignment>256 ||
      l.maxBufferSize<3840 || l.maxBindingsPerBindGroup<4) throw Error("Unsupported shadow limits");
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const commands=commandDevice(device,format,app,app.tile_validate,[caster,shadow+"\n"+terrace,copy],true);
  const ops=app.blood_alloc(1280,16)>>>0,data=app.blood_alloc(640,16)>>>0;
  if (!ops || !data || !app.canopy_mesh(data,160,0)) throw Error("No caster geometry");
  const depth=Number(new URLSearchParams(location.search).get("depth")||0);
  if (![0,1,2].includes(depth)) throw Error("Unknown depth format");
  let mode=0,split=false,released=false;
  function submit(phase=3) {
    const n=app.canopy_plan(ops,40,data,160,phase,mode,+sun.value,split,depth);
    const view=(phase===1 || phase===3)?context.getCurrentTexture().createView():null;
    if (!n || !commands.submit(ops,n,data,[640,16,0,16][phase],view,512,320)) throw Error("Rejected canopy commands");
    status.textContent=["Hard","Linear","Wide"][mode]+" · "+(split?"15 draws":"1 draw")+" · "+sun.value;
  }
  device.onuncapturederror=e=>{status.textContent=e.error.message;console.error(e.error);};
  submit(0);
  submit(1);
  document.querySelector("#mode").onclick=()=>{mode=(mode+1)%3;submit();};
  document.querySelector("#batch").onclick=()=>{split=!split;submit(1);};
  sun.oninput=()=>submit();
  document.querySelector("#save").onclick=async()=>{
    const {rgba}=await commands.read(9,512*320*4);
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([rgba]));
    a.download="canopy.rgba";
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  };
  window.addEventListener("pagehide",e=>{
    if (e.persisted || released) return;
    released=true;
    submit(2);
    if (commands.live) throw Error("Canopy retained resources");
    commands.close();
    app.blood_free(ops,1280);
    app.blood_free(data,640);
    device.destroy();
  });
}
run().catch(error=>{status.textContent=error.message;console.error(error);});
