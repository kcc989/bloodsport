import {commandDevice} from "./commands.js";
const el=q=>document.querySelector(q);
const output=el("output"),main=el("main"),canvas=el("canvas");
const mode=el("#mode"),play=el("#play"),time=el("#time"),step=el("#step");
async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const query=new URLSearchParams(location.search);
  const size=query.has("order")?(query.get("order")==="5000"?5000:500):0;
  const world=!!size || query.has("world"),first=size===5000?14:10;
  const bytes=size?176+64*Math.max(512,size):32912;
  const header=size?176:144;
  if(world) {
    document.title="Orrery · World particles";
    el("strong").textContent="ORRERY";
    el("span").textContent="Click to change viewpoint";
    el("a").href="?order=500";
    el("a").textContent="Order ↗";
    canvas.setAttribute("aria-label","Luminous vapour among brass vanes");
    mode.replaceChildren(new Option("Soft",7),new Option("Hard",8),new Option("Vanes only",9));
  }
  if(size) {
    const other=size===500?5000:500;
    el("strong").textContent="ORRERY · "+size;
    el("a").href="?order="+other;
    el("a").textContent=other+" slots ↗";
    mode.replaceChildren(...["Direct","Compact","Back to front","Sort first 25%"]
      .map((label,i)=>new Option(label,first+i)));
  }
  const initial=+mode.value;
  const [sim,scene,sprite,transfer,encode,...extra]=await Promise.all(
    ["particle_step",world?"orrery":"ridge","particle_soft","shadow","encode",...(world?["particle_project"]:[]),...(size?["particle_order"]:[])]
      .map(async name=>(await fetch(name+".wgsl")).text()));
  const adapter=await navigator.gpu.requestAdapter(),device=await adapter.requestDevice();
  const context=canvas.getContext("webgpu"),format=navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format});
  const ops=app.blood_alloc(1280,16)>>>0,data=app.blood_alloc(bytes,16)>>>0;
  const commands=commandDevice(device,format,app,app.tile_validate,[sim,scene,sprite,transfer+encode,...extra],true);
  let x=320,timer=0,ready=false,closed=false;
  const plan=(phase,reset=0,n=0)=>app.vesper_plan(ops,40,data,bytes/4,phase,x,reset,n,+mode.value);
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
    if(data) app.blood_free(data,bytes);
    context.unconfigure();
    device.destroy();
    if(!ok) throw Error("Release failed");
  }
  function fail(error) {
    close();
    output.textContent=error.message;
    console.error(error);
  }
  function render(reset,n) {
    return commands.submit(ops,plan(1,+reset,n),data,reset?bytes:header,context.getCurrentTexture().createView(),640,384);
  }
  function draw(reset,advanceBy=1) {
    const chart=+mode.value>=2 && +mode.value<=5;
    play.disabled=step.disabled=time.disabled=chart;
    const n=chart?0:reset?+time.value:advanceBy;
    if(!render(reset,n))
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
    if(query.has("measure")) {
      const times=[];
      if(size) {
        if(!render(true,8)) throw Error("Seed rejected");
        await device.queue.onSubmittedWorkDone();
        for(let variant=0;variant<5;variant++) {
          const samples=[];
          mode.value=first+(variant<2?1+variant:variant-2);
          for(let j=0;j<9;j++) {
            x=320+j;
            const start=performance.now();
            const ok=variant<2?commands.submit(ops,plan(5),data,header,null):render(false,0);
            if(!ok) throw Error("Ordering rejected");
            await device.queue.onSubmittedWorkDone();
            if(j) samples.push((performance.now()-start)*1000);
          }
          times.push(samples);
        }
        mode.value=initial;
      } else for(let j=0;j<17;j++) {
        if(!commands.submit(ops,plan(2,1,world?8:0),data,bytes,null)) throw Error("Reset rejected");
        await device.queue.onSubmittedWorkDone();
        if(world) x=320+j;
        const start=performance.now();
        if(!commands.submit(ops,plan(world?4:2,0,world?0:8),data,header,null)) throw Error("Dispatch rejected");
        await device.queue.onSubmittedWorkDone();
        if(j) times.push((performance.now()-start)*1000/(world?1:8));
      }
      x=320;
      window.snapshot=async(id=1,length=32768)=>{
        const bytes=await commands.readBuffer(id,0,length,length);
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
    mode.onchange=()=>{pause();draw(!world,0);};
    time.oninput=()=>{pause();draw(true);};
    el("#reset").onclick=()=>{pause();mode.value=initial;x=320;time.value=8;draw(true);};
    canvas.onclick=e=>{pause();x=Math.min(639,Math.floor(e.offsetX));draw(!world,0);};
    draw(true);
    main.inert=closed;
  } catch(error) {fail(error);}
}
run().catch(error=>{output.textContent=error.message;console.error(error);});
