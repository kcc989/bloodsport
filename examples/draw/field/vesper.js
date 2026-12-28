import {commandDevice} from "./commands.js";
const el=q=>document.querySelector(q);
const output=el("output"),main=el("main"),canvas=el("canvas");
const mode=el("#mode"),play=el("#play"),time=el("#time"),step=el("#step");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [sim,scene,sprite,transfer,encode]=await Promise.all(
    ["particle_step","ridge","particle_soft","shadow","encode"]
      .map(async name=>(await fetch(name+".wgsl")).text()));
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const ops=app.blood_alloc(1280,16)>>>0,data=app.blood_alloc(32864,16)>>>0;
  const commands=commandDevice(device,format,app,app.tile_validate,[sim,scene,sprite,transfer+encode],true);
  let x=320,timer=0,ready=false,closed=false;
  const plan=(phase,reset=0,n=0)=>app.vesper_plan(ops,40,data,8216,phase,x,reset,n,+mode.value);
  function pause() {
    clearInterval(timer);
    timer=0;
    play.textContent="Play";
  }
  function close() {
    if(closed) return;
    closed=true;
    main.inert=true;
    pause();
    const ok=!ready || (commands.submit(ops,plan(3),data,0,null) && commands.live===0);
    commands.close();
    if(ops) app.blood_free(ops,1280);
    if(data) app.blood_free(data,32864);
    context.unconfigure();
    device.destroy();
    if(!ok) throw Error("Release failed");
  }
  function fail(error) {
    close();
    output.textContent=error.message;
    console.error(error);
  }
  function draw(reset) {
    const chart=+mode.value>=2 && +mode.value<=5;
    play.disabled=step.disabled=time.disabled=chart;
    const n=chart?0:reset?+time.value:1;
    if(!commands.submit(ops,plan(1,+reset,n),data,reset?32864:96,context.getCurrentTexture().createView(),640,384))
      return fail(Error("Frame rejected"));
    output.textContent=(chart?"Calibration":(+time.value/8).toFixed(3)+" s")+" · "+commands.live+" resources";
  }
  function advance() {
    time.value=(+time.value+1)%25;
    draw(+time.value===0);
  }
  try {
    if(!ops || !data) throw Error("Missing command storage");
    device.onuncapturederror=e=>fail(e.error);
    const result=await commands.submitChecked(ops,plan(0),data,0,null);
    if(!result.ok) throw Error(result.message+JSON.stringify(result.diagnostics));
    ready=true;
    if(new URLSearchParams(location.search).has("measure")) {
      const times=[];
      for(let j=0;j<17;j++) {
        if(!commands.submit(ops,plan(2,1),data,32864,null)) throw Error("Reset rejected");
        await device.queue.onSubmittedWorkDone();
        const start=performance.now();
        if(!commands.submit(ops,plan(2,0,8),data,96,null)) throw Error("Dispatch rejected");
        await device.queue.onSubmittedWorkDone();
        if(j) times.push((performance.now()-start)*1000/8);
      }
      window.snapshot=async()=>{
        const bytes=await commands.readBuffer(1,0,32768,32768);
        let result="";
        for(let i=0;i<bytes.length;i+=8192) result+=String.fromCharCode(...bytes.subarray(i,i+8192));
        return btoa(result);
      };
      window.timings=times;
    }
    window.addEventListener("pagehide",e=>{pause();if(!e.persisted) close();});
    play.onclick=()=>{
      if(timer) return pause();
      play.textContent="Pause";
      timer=setInterval(advance,125);
    };
    step.onclick=()=>{pause();advance();};
    mode.onchange=time.oninput=()=>{pause();draw(true);};
    el("#reset").onclick=()=>{pause();mode.value=0;x=320;time.value=8;draw(true);};
    canvas.onclick=e=>{pause();x=Math.min(639,Math.floor(e.offsetX));draw(true);};
    draw(true);
    main.inert=closed;
  } catch(error) {fail(error);}
}
run().catch(error=>{output.textContent=error.message;console.error(error);});
