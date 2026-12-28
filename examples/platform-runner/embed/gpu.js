import {mountInput} from "./app.js";
import {drawList} from "./list.js";

// The draw list owns its leases. Only a published generation touches the canvas.
async function build(device,code,format) {
  const list=await drawList(device,code,format,1);
  try {
    const target=list.target();
    const meshes=[list.mesh(new Float32Array([-.8,-.8,1, .8,-.8,1, 0,.8,1]),new Uint32Array([0,1,2]))];
    const materials=[list.material(new Float32Array([1,.7,.1,1]))];
    const pass=new Float32Array([1,0,0,1, 0,1,0,1, 0,0,1,.1, 0,0,0,10, 0,0,.5,1, 0,0,1,.2]);
    const draws=new Uint32Array(16);
    draws[3]=3;
    new Float32Array(draws.buffer,16).set([1,0,0,0, 0,1,0,0, 0,0,1,0]);
    return {
      close:list.close,
      render(context,canvas,{held,presses},blue) {
        if(!target.resize(canvas.width,canvas.height)) return false;
        pass[3]=canvas.height/canvas.width;
        pass[16]=Number(held);
        pass[17]=presses%2;
        pass[18]=blue;
        const encoder=device.createCommandEncoder();
        list.encode(encoder,target,context.getCurrentTexture().createView(),pass,draws,meshes,materials);
        device.queue.submit([encoder.finish()]);
        return true;
      }
    };
  } catch(error) {
    list.close();
    throw error;
  }
}

export function mountGPU(api,canvas,config,code,gpu=navigator.gpu) {
  const input=mountInput(api,canvas,config);
  const {signal}=input;
  let status="idle", generation=0, detail="", active;
  function retire(next,message="") {
    generation++;
    status=next;
    detail=message;
    const old=active;
    active=null;
    if(old) {
      old.events.abort();
      old.context?.unconfigure();
      old.renderer?.close();
      old.device.destroy();
    }
  }
  async function retry() {
    if(signal.aborted || status==="ready" || status==="pending") return false;
    retire("pending");
    const ticket=generation;
    const current=()=>!signal.aborted && ticket===generation;
    try {
      const adapter=await gpu?.requestAdapter();
      if(!current()) return false;
      const context=adapter && canvas.getContext("webgpu");
      if(!context) { retire("unsupported","No WebGPU adapter or canvas"); return false; }
      const format=gpu.getPreferredCanvasFormat();
      const device=await adapter.requestDevice();
      if(!current()) { device.destroy(); return false; }
      active={device,events:new AbortController()};
      device.lost.then(info=>{
        if(current()) retire("lost",info.reason);
      });
      device.addEventListener("uncapturederror",event=>{
        if(current()) retire("failed",event.error.message);
      },{signal:active.events.signal});
      const renderer=await build(device,code,format);
      if(!current()) { renderer.close(); return false; }
      active.renderer=renderer;
      context.configure({device,format});
      active.context=context;
      status="ready";
      return true;
    } catch(error) {
      if(current()) retire("failed",error.message);
      return false;
    }
  }
  return {
    signal,retry,
    state:()=>({...input.state(),status,detail,generation}),
    frame(blue=0.5){
      const ticket=generation;
      return ()=>{
        if(signal.aborted || ticket!==generation || status!=="ready") return false;
        try { return active.renderer.render(active.context,canvas,input.state(),blue); }
        catch(error) { retire("failed",error.message); return false; }
      };
    },
    close(){
      if(signal.aborted) return;
      retire("closed");
      input.close();
    }
  };
}
