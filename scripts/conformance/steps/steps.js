import {litTarget} from "./lit.js";
const $ = id => document.getElementById(id);
const binary = async name => {
  const response = await fetch(name);
  if (!response.ok) throw Error(name);
  return new Uint8Array(await response.arrayBuffer());
};
async function open() {
  const [solver, client, data, rgba, original, code] = await Promise.all(
    ["solver.wasm","app.wasm","steps.glb","knight.rgba","keys.bin","lit.wgsl"].map(binary));
  const load = async (wasm, imports={}) => {
    const app = (await WebAssembly.instantiate(wasm,imports)).instance.exports;
    app.__wasm_call_ctors?.();
    return app;
  };
  const app = await load(client,{env:await load(solver)});
  const adapter = await navigator.gpu?.requestAdapter();
  if (!adapter) throw Error("WebGPU adapter required");
  const device = await adapter.requestDevice(), canvas=document.querySelector("canvas");
  const allocations=[];
  let target, closed=false, playing=false;
  function alloc(size) {
    const p = app.blood_alloc(size,16)>>>0;
    if (!p) throw Error("allocation failed");
    allocations.push([p,size]);
    return p;
  }
  function close(){
    if (closed) return;
    playing=false;
    closed=true;
    target?.close();
    for (const [p,n] of allocations.reverse()) app.blood_free(p,n);
    allocations.length=0;
    device.destroy();
  }
  addEventListener("pagehide",close,{once:true});
  const bytes=(p,n)=>new Uint8Array(app.memory.buffer,p,n);
  const source=alloc(data.length), keys=alloc(120), trace=alloc(4800*4), poses=alloc(4920*48);
  const bind=alloc(3716*48), indices=alloc(12450*4), counts=alloc(16);
  const view=alloc(112), ground=alloc(64), joints=alloc(41*48);
  bytes(source,data.length).set(data);
  if (!app.rig_textured(source,data.length,50,bind,3716,poses,4920,indices,12450,counts,4,.8))
    throw Error("unexpected mesh");
  target=await litTarget(canvas,device,new TextDecoder().decode(code),
    new Uint32Array(app.memory.buffer,indices,12450),3716,1,12444,4,
    {joints:41,bind:bytes(bind,3716*48),shadowSize:512,atlas:{width:1024,height:1024,rgba}});
  let input=original.slice(), mode, rows, elapsed;
  function simulate(m) {
    mode=m;
    $("mode").selectedIndex=m;
    bytes(keys,120).set(input);
    const start=performance.now();
    if (app.steps(source,data.length,keys,120,m,trace,4800,poses,4920)!==120) throw Error("simulation failed");
    elapsed=performance.now()-start;
    rows=new Float32Array(app.memory.buffer,trace,4800).slice();
  }
  function draw(t,m=mode) {
    if (m!==mode) simulate(m);
    $("tick").value=t;
    if (!app.rig_batch(bind,3716,poses,4920,ground,4,view,1,joints,41,t,1,512,512,.86,1,1,0))
      throw Error("invalid palette");
    target.submit(512,512,bytes(view,112),bytes(ground,64),bytes(joints,41*48));
    const i=t*40;
    $("time").value="TICK "+String(t).padStart(3,"0")+" / 119";
    $("state").textContent=["RUN","WALK","REVERSE","JUMP"][rows[i+5]];
    $("speed").value=t?((rows[i+2]-rows[i-38])*60).toFixed(2)+" m/s":"—";
    $("peak").value=(1000*rows[i+7]).toFixed(1)+" mm";
    $("support").value=rows[i+4]?"On deck":"Airborne";
    for (const [leg,label] of ["left","right"].entries()){
      const j=i+8+16*leg;
      const drift=Math.hypot(...[0,1,2].map(k=>rows[j+7+k]-rows[j+3+k]));
      if (t && rows[j]<rows[j-40]) {
        const speed=60*Math.hypot(rows[j+7]-rows[j-33]-(rows[i+3]-rows[i-37]),
          rows[j+8]-rows[j-32],rows[j+9]-rows[j-31]);
        $(label).value="Release · "+speed.toFixed(2)+" m/s";
      } else {
        $(label).value=rows[j]===1?(1000*drift).toFixed(1)+" mm":rows[j]?"Blending":"Released";
      }
    }
  }
  const tick=()=>+$("tick").value;
  let timer;
  function pause(){cancelAnimationFrame(timer);playing=false;$("play").textContent="Play";}
  $("play").onclick=()=>{
    if (playing) return pause();
    const start=performance.now(), at=tick();
    playing=true;
    $("play").textContent="Pause";
    function animate(now){
      if (!playing) return;
      draw((at+Math.floor(Math.max(0,now-start)*($("slow").checked ? .015 : .06)))%120);
      timer=requestAnimationFrame(animate);
    }
    timer=requestAnimationFrame(animate);
  };
  $("slow").onchange=pause;
  $("tick").oninput=()=>{pause();draw(tick())};
  $("mode").onchange=()=>{pause();draw(tick(),$("mode").selectedIndex)};
  function change(reset) {
    pause();
    if (reset) input=original.slice();
    else input[tick()]=3;
    simulate(mode);
    draw(tick());
  }
  $("jump").onclick=()=>change(false);
  $("reset").onclick=()=>change(true);
  addEventListener("keydown",e=>{
    if(e.code==="Space" && !e.repeat && e.target===document.body){e.preventDefault();change(false)}
  });
  draw(tick(),5);
  window.lab={
    draw, close, released:()=>closed && !allocations.length,
    evidence:()=>({elapsed,trace:Array.from(rows),palette:Array.from(new Float32Array(app.memory.buffer,poses,4920*12))}),
    async xyz(){
      const data=new Float32Array((await target.readVertices(3716*16)).buffer);
      return Array.from(data.filter((_,i)=>i%4!==3));
    },
    capture(t,m){ draw(t,m); return canvas.toDataURL() }
  };
}
open().catch(e=>{$("time").value=String(e); throw e});
