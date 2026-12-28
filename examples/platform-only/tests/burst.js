async ({budget,native}) => {
  const {attach,eventQueue,Kind}=await import("./host.js");
  const {instance}=await WebAssembly.instantiateStreaming(fetch("./probe.wasm"));
  const app=instance.exports;
  const bytes=Uint8Array.from(atob(native),ch=>ch.charCodeAt(0)), cap=bytes.length;
  const p=app.blood_alloc(cap+16,16);
  if(!p) throw Error("Allocation");
  function replay(){
    if(app.bs_web_record_keys(p,cap,1,44,13,14,p+cap,3)!==1 ||
        new Uint32Array(app.memory.buffer,p+cap,3).join()!=="10245,2,2") throw Error("Replay");
  }
  new Uint8Array(app.memory.buffer,p,cap).set(bytes);
  replay();
  let used=app.bs_web_record_begin(p,cap);
  const el=document.querySelector("canvas"), q=eventQueue(256), delays=[], devices=[];
  const pad={mapping:"standard",id:"fixture",index:1,connected:true,axes:[0],buttons:[]};
  Object.defineProperty(navigator,"getGamepads",{configurable:true,value:()=>[null,pad]});
  el.focus();
  let locked=true;
  Object.defineProperty(document,"pointerLockElement",{configurable:true,get:()=>locked?el:null});
  document.exitPointerLock=()=>{
    locked=false;
    document.dispatchEvent(new Event("pointerlockchange"));
  };
  let recording=false, sequence=0;
  function drain(max){
    for(let i=0;i<max;i++){
      const e=q.take();
      if(!e) return;
      delays.push(Number(host.nowNs()-e.t_ns)/1e6);
      used=app.bs_web_record_append(p,cap,1,e.kind,e.a,e.b,BigInt(e.device),e.t_ns);
      if(used<=0) throw Error("Append");
    }
  }
  const host=attach(el,e=>{
    if(e.kind===Kind.Motion) {
      if(e.position?.x!==e.a || e.position?.y!==e.b) throw Error("Stale motion");
    } else if(e.position!==null) throw Error("Unexpected absolute pointer");
    if(e.sequence!==sequence++) throw Error("Sequence gap");
    if(!recording || e.kind===Kind.Capture) return;
    if(e.kind===Kind.PadAdded || e.kind===Kind.PadRemoved) { devices.push(e.kind); return; }
    let status=q.offer(e);
    if(status==="full"){ drain(budget); status=q.offer(e); }
    if(status!=="accepted") throw Error("Lost event");
  },null,{coalesced:true,positions:true});
  try {
    document.dispatchEvent(new Event("pointerlockchange"));
    const before=host.nowNs();
    Object.defineProperty(performance,"now",{configurable:true,value:()=>0});
    if(host.nowNs()!==before || !host.clockCorrections()) throw Error("Clock reversal");
    delete performance.now;
    const key=type=>el.dispatchEvent(new KeyboardEvent(type,{code:"Space"}));
    const start=performance.now();
    recording=true;
    key("keydown");
    for(let i=0;i<2048;i++){
      if(i===1024){el.blur();el.focus();key("keydown");}
      const move=new PointerEvent("pointermove",{pointerType:"mouse"});
      Object.defineProperty(move,"getCoalescedEvents",{value:()=>[0,1,2,3].map(j=>({
        offsetX:(4*i+j)%320,offsetY:i%240,movementX:j-1,movementY:-2
      }))});
      el.dispatchEvent(move);
      pad.axes[0]=i%2?1:-1;
      host.pollPads();
    }
    key("keyup");
    drain(256);
    const ms=performance.now()-start;
    recording=false;
    const stats=q.pressure();
    if(locked || devices.join()!=="17,18,17" || used!==cap || stats.pending || stats.clockRejections ||
       stats.discarded || !stats.fullAttempts || stats.highWater!==256) throw Error("Pressure");
    replay();
    let binary="";
    for(const b of new Uint8Array(app.memory.buffer,p,cap)) binary+=String.fromCharCode(b);
    return {data:btoa(binary),delays,ms,peak:stats.highWater,full:stats.fullAttempts};
  } finally {
    delete performance.now;
    delete navigator.getGamepads;
    host();
    delete document.pointerLockElement;
    delete document.exitPointerLock;
    app.blood_free(p,cap+16);
  }
}
