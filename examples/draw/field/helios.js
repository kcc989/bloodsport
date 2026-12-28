import {commandDevice} from "./commands.js";
const el=q=>document.querySelector(q);
const canvas=el("canvas"),main=el("main"),output=el("output"),time=el("#time");
const play=el("#play"),pick=el("#pick"),light=el("#light"),gain=el("#gain"),mode=el("#mode");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const [scene,selection,step,project,order,soft,base,extract,reduce,expand,grade,transfer,meter]=
    await Promise.all(["helios","selection","particle_step","particle_project","particle_order",
      "particle_soft","bloom","bloom_extract","bloom_reduce","bloom_expand","bloom_grade","shadow","meter"]
      .map(async name=>(await fetch(name+".wgsl")).text()));
  const sources=[scene,selection,step,project,order,soft,base+extract,base+reduce,base+expand,transfer+base+grade,meter];
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const measure=new URLSearchParams(location.search).has("measure");
  const l=device.limits;
  if(l.maxColorAttachments<2 || l.maxColorAttachmentBytesPerSample<16 ||
     l.maxStorageBufferBindingSize<(measure?3932160:32000) || l.maxComputeWorkgroupStorageSize<4160) {
    device.destroy();
    throw Error("Insufficient Helios limits");
  }
  const format=navigator.gpu.getPreferredCanvasFormat(),context=canvas.getContext("webgpu");
  context.configure({device,format});
  const ops=app.blood_alloc(2560,16)>>>0,data=app.blood_alloc(33024,16)>>>0;
  const commands=commandDevice(device,format,app,app.tile_validate,sources,true);
  let ready=false,closed=false,ids,pending,timer=0;
  const plan=(phase,reset=0,steps=0)=>app.helios_plan(ops,80,data,8256,phase,reset,steps,
    +pick.value,+light.value,+gain.value,+mode.value);
  function pause() {
    clearTimeout(timer);
    timer=0;
    play.textContent="Play";
  }
  function close() {
    if(closed) return;
    closed=true;
    main.inert=true;
    pause();
    const ok=!ready || (commands.submit(ops,plan(3,+measure),data,0,null) && commands.live===0);
    commands.close();
    if(ops) app.blood_free(ops,2560);
    if(data) app.blood_free(data,33024);
    context.unconfigure();
    device.destroy();
    if(!ok) throw Error("Release failed");
  }
  function fail(error) {
    close();
    output.textContent=error.message;
    console.error(error);
  }
  function draw(reset=0,steps=0) {
    if(!commands.submit(ops,plan(1,reset,steps),data,reset?33024:256,context.getCurrentTexture().createView(),640,384))
      throw Error("Frame rejected");
    output.textContent=(+time.value/8).toFixed(3)+" s · "+commands.live+" resources";
  }
  function advance() {
    time.value=(+time.value+1)%25;
    const reset=+(+time.value===0);
    draw(reset,1-reset);
  }
  async function tick() {
    const handle=timer,start=performance.now();
    advance();
    await device.queue.onSubmittedWorkDone();
    if(timer===handle && !closed) timer=setTimeout(()=>tick().catch(fail),Math.max(0,125-performance.now()+start));
  }
  try {
    if(!ops || !data) throw Error("Missing packet storage");
    device.onuncapturederror=e=>fail(e.error);
    const checked=await commands.submitChecked(ops,plan(0,+measure),data,0,null);
    if(!checked.ok) throw Error(checked.message+JSON.stringify(checked.diagnostics));
    ready=true;
    window.addEventListener("pagehide",e=>{
      pause();
      if(!e.persisted) {
        if(pending) pending.finally(close);
        else close();
      }
    });
    if(measure) {
      const times=[];
      for(let i=0;i<10;i++) {
        const start=performance.now();
        draw(+!i,i?1:4);
        await device.queue.onSubmittedWorkDone();
        if(i) times.push(performance.now()-start);
      }
      window.timings=times;
      window.inspectFrame=async()=>{
        if(!commands.submit(ops,plan(2),data,0,null)) throw Error("Meter rejected");
        const pair=await commands.readBuffer(46,0,3932160,3932160);
        return Array.from(new Uint16Array(pair.buffer).filter((_,i)=>i%4096<8));
      };
    }
    play.onclick=()=>{
      if(timer) return pause();
      play.textContent="Pause";
      timer=setTimeout(()=>tick().catch(fail),0);
    };
    el("#step").onclick=()=>{pause();advance();};
    el("#reset").onclick=()=>{
      pause();
      time.value=8;pick.value=2;light.value=100;gain.value=65;mode.value=2;
      draw(1,8);
    };
    mode.onchange=pick.onchange=light.oninput=gain.oninput=()=>{pause();draw();};
    time.oninput=()=>{pause();draw(1,+time.value);};
    canvas.onclick=async e=>{
      pause();
      const x=Math.floor(e.offsetX*640/canvas.clientWidth),y=Math.floor(e.offsetY*384/canvas.clientHeight);
      if(x<0 || y<0 || x>=640 || y>=384 || pending) return;
      main.inert=true;
      try {
        // Opaque geometry is fixed. Reuse one ID readback across all light and particle changes.
        if(!ids) {
          pending=commands.read(3,983040);
          ids=(await pending).rgba;
        }
        pick.value=ids[(640*y+x)*4];
        draw();
      } catch(error) {fail(error);}
      finally {pending=null;main.inert=closed;}
    };
    draw(1,8);
    main.inert=false;
  } catch(error) {fail(error);}
}
run().catch(error=>{output.textContent=error.message;console.error(error);});
