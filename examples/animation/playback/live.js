import {litTarget} from "./lit.js";

const el=s=>document.querySelector(s);
const check=(ok,msg)=>{if(!ok) throw Error(msg);};
const read=async path=>{
  const response=await fetch(path);
  check(response.ok,path);
  return new Uint8Array(await response.arrayBuffer());
};
async function main() {
  const test=location.search==="?test";
  const start=performance.now();
  const [device,{instance:{exports:app}},data,code,rgba]=await Promise.all([
    navigator.gpu.requestAdapter().then(adapter=>adapter.requestDevice({requiredFeatures:test?["timestamp-query"]:[]})),
    WebAssembly.instantiateStreaming(fetch("rig.wasm")),
    read("frames.glb"),fetch("lit.wgsl").then(r=>r.text()),read("knight.rgba")
  ]);
  const loaded=performance.now();
  device.addEventListener("uncapturederror",e=>fail(e.error));
  app.__wasm_call_ctors?.();
  const owned=[];
  let key,target,cpuTarget,timer,request,closed=false;
  window.release=()=>{
    if(closed) return;
    closed=true;
    cancelAnimationFrame(request);
    timer?.close();
    cpuTarget?.close();
    target?.close();
    if(key) app.live_close(key);
    while(owned.length) app.blood_free(...owned.pop());
    device.destroy();
    window.released=true;
  };
  window.addEventListener("pagehide",window.release,{once:true});
  function alloc(n) {
    const p=app.blood_alloc(n,16)>>>0;
    check(p,"Allocation failed");
    owned.push([p,n]);
    return p;
  }
  const nv=3716, nj=41, ni=12444;
  const times=alloc(200), slots=alloc(200), joints=alloc(50*nj*48), weights=alloc(400);
  const retained=owned.length;
  const raw=alloc(data.length);
  const bind=alloc(nv*48), offsets=alloc(nv*100), indices=alloc((ni+6)*4), counts=alloc(16);
  const bytes=(p,n)=>new Uint8Array(app.memory.buffer,p,n);
  const floats=(p,n)=>new Float32Array(app.memory.buffer,p,n);
  const words=(p,n)=>new Uint32Array(app.memory.buffer,p,n);
  bytes(raw,data.length).set(data);
  const restore=performance.now();
  key=app.live_open(raw,data.length);
  check(key,"No live clip");
  check(app.live_inputs(key,bind,nv,indices,ni+6,counts,4,offsets,nv*25),"Fixture preparation");
  check(words(counts,3).every((v,i)=>v===[nv,ni,nj][i]),"Fixture layout");
  const packed=performance.now();
  const testIndices=test?words(indices,ni).slice():null;
  target=await litTarget(el("canvas"),device,code,words(indices,ni),nv,50,ni,0,{
    frames:true,bind:bytes(bind,nv*48),morph:floats(offsets,nv*25),joints:nj,
    shadowSize:256,atlas:{width:1024,height:1024,rgba},initialLimit:6<<20,frameLimit:100000
  });
  while(owned.length>retained) app.blood_free(...owned.pop());
  let ref=0;
  const view=new Uint8Array(112),empty=new Uint8Array();
  function prepare(count,rows,seconds) {
    const scale=count===1?3.3:count===10?2.15:1.86;
    new Float32Array(view.buffer).set([1,0,0,scale*.6,0,1,0,scale,0,0,-1,.1,0,0,5,30,
                                     -.6,1,.55,4,0,0,0,2]);
    new Uint32Array(view.buffer,96).set([nv,count,0,nj]);
    const clock=floats(times,rows), map=words(slots,count);
    for(let i=0;i<rows;i++) clock[i]=(seconds+i*.137)%.8;
    for(let i=0;i<count;i++) map[i]=i%rows;
  }
  function sample(n,rows,full=false,mode=1) {
    const result=app.live_sample(key,mode,times,rows,slots,n,joints,n*nj,weights,n*2,
                                 full?ref:0,full?n*nv*12:0);
    check(result,"Rejected sample");
    return result;
  }
  function submit(n) {
    check(target.submit(800,480,view,empty,bytes(joints,n*nj*48),floats(weights,n*2)),"Rejected draw");
  }
  async function verify(n) {
    const native=new Float32Array((await read(n+".ref")).buffer);
    const wasm=floats(ref,n*nv*12);
    const gpu=new Float32Array((await target.readVertices(n*nv*48,true)).buffer);
    check(gpu.length===native.length&&wasm.length===native.length,"Short read");
    const peak=[0,0,0,0];
    const gpuBits=new Uint32Array(gpu.buffer),nativeBits=new Uint32Array(native.buffer);
    for(let i=0;i<native.length;i++) {
      const j=i-4*n*nv;
      if(j<0&&i%4===3) {
        check(gpuBits[i]===nativeBits[i],"Packed UV");
        continue;
      }
      const lane=j<0?0:j%8<3?1:j%8===7?3:2;
      peak[lane]=Math.max(peak[lane],Math.abs(native[i]-gpu[i]),Math.abs(native[i]-wasm[i]));
    }
    check(peak.every(x=>x<.0001)&&peak[3]===0,"Frame mismatch "+peak);
    console.log("peak "+n+" "+JSON.stringify(peak));
  }
  const built=performance.now();
  prepare(10,10,0);
  sample(10,10,false,2);
  submit(10);
  await device.queue.onSubmittedWorkDone();
  const first=performance.now();
  console.log("startup ms "+JSON.stringify({load:loaded-start,restore:packed-restore,
    pipelines:built-packed,firstDraw:first-built,total:first-start,linear:app.memory.buffer.byteLength}));
  if(test) {
    const linear=app.memory.buffer.byteLength;
    const costs=[];
    for(let frame=0;frame<125;frame++) {
      const t=performance.now();
      prepare(10,10,.0371+frame*.0193);
      check(sample(10,10,false,2)===1,"Unexpected cache hit");
      submit(10);
      await device.queue.onSubmittedWorkDone();
      if(frame>=5) costs.push(performance.now()-t);
    }
    costs.sort((a,b)=>a-b);
    console.log("120 draws p50/p95/p99 ms "+JSON.stringify([(costs[59]+costs[60])/2,costs[113],costs[118]]));
    check(linear===app.memory.buffer.byteLength,"Playback memory grew");
    const previous=bytes(joints,10*nj*48).slice();
    check(sample(10,10,false,2)===2,"Cache miss");
    const current=bytes(joints,previous.length);
    check(previous.every((v,i)=>v===current[i]),"Cache mismatch");
    ref=alloc(nv*50*48);
    const {instrument}=await import("./timing.js");
    cpuTarget=await litTarget(document.createElement("canvas"),device,code,testIndices,nv,50,ni,0,{
      frames:true,shadowSize:256,atlas:{width:1024,height:1024,rgba},frameLimit:112+nv*50*48
    });
    prepare(1,1,0);
    new Uint32Array(view.buffer,108)[0]=0;
    try {
      cpuTarget.submit(800,480,view,empty);
      throw Error("Short CPU frame accepted");
    } catch(e) { if(!(e instanceof RangeError)) throw e; }
    timer=instrument(device);
    for(const n of [1,10,50]) {
      const results=[[],[]];
      for(let frame=0;frame<25;frame++) {
        prepare(n,n,.0371+frame*.0193);
        // Alternate the first submitted path to distribute warmup effects.
        for(const cpu of (frame%2?[true,false]:[false,true])) {
          new Uint32Array(view.buffer,108)[0]=cpu?0:nj;
          timer.reset();
          const t=performance.now();
          sample(n,n,cpu);
          const sampling=performance.now()-t;
          if(cpu) check(cpuTarget.submit(800,480,view,bytes(ref,n*nv*48)),"CPU draw");
          else submit(n);
          await device.queue.onSubmittedWorkDone();
          const total=performance.now()-t;
          const timing=await timer.read(112+n*(cpu?nv*48:1976),cpu);
          if(frame>=5) results[Number(cpu)].push({sampling,total,...timing});
        }
      }
      await verify(n);
      const snapshot=await cpuTarget.readVertices(n*nv*48,true);
      const expected=bytes(ref,n*nv*48);
      check(snapshot.every((v,i)=>v===expected[i]),"CPU frame upload");
      for(const [j,values] of results.entries()) {
        const summary={};
        for(const field of Object.keys(values[0])) {
          const sorted=values.map(r=>r[field]).sort((a,b)=>a-b);
          summary[field]=[(sorted[9]+sorted[10])/2,sorted[18]].map(x=>+x.toFixed(4));
        }
        console.log("p50/p95 "+(j?"CPU ":"GPU ")+n+" "+JSON.stringify(summary));
      }
    }
    cpuTarget.close();cpuTarget=null;
    app.blood_free(...owned.pop());ref=0;
    timer.close();timer=null;
  }
  const slider=el("input"), shared=el("[type=checkbox]"), select=el("select");
  let playing=!test,epoch=performance.now(),busy=false,dirty=false;
  window.updates=0;
  async function update() {
    if(closed) return;
    if(busy) {dirty=true;return;}
    busy=true;
    try {
      cancelAnimationFrame(request);
      if(playing) slider.value=((performance.now()-epoch)/1000)%.8;
      const n=+select.value, rows=shared.checked?1:n;
      prepare(n,rows,+slider.value);
      sample(n,rows,false,2);
      submit(n);
      await device.queue.onSubmittedWorkDone();
      el("output").textContent=n+" rigs · "+rows+(rows===1?" pose ":" poses ")+"· "+Number(slider.value).toFixed(3)+" s";
      window.updates++;
      busy=false;
      if(!closed&&(dirty||playing)) request=requestAnimationFrame(update);
      dirty=false;
    } catch(e) {fail(e);}
  }
  function toggle(value) {
    playing=value;
    epoch=performance.now()-1000*Number(slider.value);
    el("button").textContent=playing?"Pause":"Play";
    return update();
  }
  el("button").onclick=()=>toggle(!playing);
  select.onchange=shared.onchange=update;
  slider.oninput=()=>toggle(false);
  if(test) {select.value="50";slider.value=.4217;}
  await toggle(playing);
  window.done=!window.failed;
}
function fail(error) {window.release?.();window.failed=true;el("output").textContent=error.message;console.error(error.stack);}
main().catch(fail);
