import {mountGPU} from "./gpu.js";
import {startSelected,readSelected} from "./host.js";

function check(condition,label) { if(!condition) throw Error(label); }
const tick=()=>new Promise(resolve=>requestAnimationFrame(resolve));

export async function setup({api,canvases:[a,b]},file,low,high,bad) {
  const code=await (await fetch("./list.wgsl")).text();
  const size=164001, start=api.memory.buffer.byteLength;
  const live=new Set(), devices=new Set();
  let created=0, released=0, cycles=0,frames=0;
  const tracked={...api,
    blood_alloc(n,align){
      const ptr=api.blood_alloc(n,align)>>>0;
      check(ptr && !live.has(ptr) && live.size<2,"WASM allocation");
      live.add(ptr);
      return ptr;
    },
    blood_free(ptr,n){
      check(live.delete(ptr),"double free");
      api.blood_free(ptr,n);
    }
  };
  let available=false;
  const gpu={
    getPreferredCanvasFormat:()=>navigator.gpu.getPreferredCanvasFormat(),
    async requestAdapter(){
      if(!available) return null; // simulate missing adapter before explicit retry
      const adapter=await navigator.gpu.requestAdapter();
      if(!adapter) return null;
      return {async requestDevice(){
        const device=await adapter.requestDevice();
        devices.add(device);
        created++;
        check(devices.size<=2,"device bound");
        device.lost.then(()=>{ devices.delete(device); released++; });
        return device;
      }};
    }
  };
  check(typeof navigator.gpu?.requestAdapter==="function" &&
    typeof FileReader==="function","WebGPU and selected files required");
  check(file.size===size && (await startSelected(file,size-1).next()).status===-9,"budget");
  const sizeOfState=api.pulse_size();
  const state=api.blood_alloc(sizeOfState+4,16)>>>0;
  check(state,"reload allocation");
  const liveBytes=state+sizeOfState, staging=liveBytes+2;
  const memory=()=>new Uint8Array(api.memory.buffer);
  memory().fill(0,state,staging+2);
  const blue=()=>memory()[liveBytes]===49 ? 25 : memory()[liveBytes]===57 ? 225 : 128;
  const colors=[low,high];
  const request=file=>({ticket:api.pulse_request(state,1),result:readSelected(file,2)});
  function commit(ticket,{status,bytes}) {
    if(bytes) memory().set(bytes,staging);
    return api.pulse_commit(state,1,ticket,BigInt(status),staging,2,liveBytes,2);
  }
  let deferred=null, rejected=0;
  const readback=document.createElement("canvas");
  readback.width=readback.height=1;
  const ctx=readback.getContext("2d",{willReadFrequently:true});
  function verifyColor(expected) {
    ctx.drawImage(a,1,1,1,1,0,0,1,1);
    check(Math.abs(ctx.getImageData(0,0,1,1).data[2]-expected)<=1,"visible color");
  }
  const peer=mountGPU(tracked,b,"J3",code,gpu);
  check(!await peer.retry() && peer.state().status==="unsupported" &&
    !peer.frame()() && !devices.size,"unavailable adapter");
  available=true;
  check(await peer.retry(),peer.state().detail);
  const device=c=>c.getContext("webgpu").getConfiguration()?.device;
  const stable=device(b);
  async function releaseDeferred() {
    const old=deferred;
    check(commit(old.ticket,await old.result)===-5,"late publication");
    rejected++;
    deferred=null;
  }
  async function cycle() {
    const view=mountGPU(tracked,a,"K4",code,gpu);
    let stream=startSelected(file,size);
    try {
      const opening=view.retry();
      const cancelled=stream.next();
      check((await stream.next()).status===-7,"overlapping reads");
      stream.cancel();
      check((await cancelled).status===-8,"cancel");
      stream.close();
      check((await stream.next()).status===-5,"stale read");
      stream=startSelected(file,size);
      check(await opening,"open "+view.state().detail);
      a.focus();
      const previous=blue(), next=cycles%2 ? 225 : 25;
      let offset=0, eof=false, invalid, winner;
      if(deferred) await releaseDeferred();
      for(let i=0;i<24;i++){
        const read=eof ? null : stream.next();
        await tick();
        a.dispatchEvent(new KeyboardEvent(i%2 ? "keyup":"keydown",{code:"KeyK"}));
        if(i===0) invalid=request(bad);
        if(i===3) check(commit(invalid.ticket,await invalid.result)===-1,"invalid color");
        if(i===4) deferred=request(colors[1-cycles%2]);
        if(i===9) check(commit(deferred.ticket,{status:-8})===-8,"cancel reload");
        if(i===10) winner=request(colors[cycles%2]);
        if(i===12) {
          a.width=a.width===320 ? 300 : 320;
          const stale=view.frame(),old=device(a);
          old.destroy();
          await old.lost;
          check(view.state().status==="lost" && !stale(),"lost");
          check(peer.frame()() && device(b)===stable,"peer during loss");
          check(await view.retry() && !stale(),"retry");
        }
        if(read) {
          const {status,bytes}=await read;
          check(status>=0,"read");
          if(!status) eof=true;
          else for(const byte of bytes) check(byte===(offset++ & 255),"corruption");
        }
        if(i===15) await releaseDeferred();
        if(i===18) check(commit(winner.ticket,await winner.result)===1,"publish");
        if(i===21) deferred=request(colors[1-cycles%2]);
        check(blue()===(i<18 ? previous : next),"live bytes");
        check(view.frame(blue()/255)() && peer.frame()(),"draw");
        if([0,12,15,18].includes(i)) verifyColor(i<18 ? previous : next);
        frames++;
      }
      check(eof && offset===size,"complete read");
      check(view.state().presses===12 && !view.state().held && !view.state().full,"input");
      check(!peer.state().presses && !peer.state().full,"peer isolation");
      const stale=view.frame(),old=device(a);
      await old.queue.onSubmittedWorkDone();
      check(commit(deferred.ticket,{status:-8})===-8,"cancel on unmount");
      check(api.pulse_revision(state,1)===BigInt(cycles+1),"revision");
      view.close();
      await old.lost;
      check(!stale() && !await view.retry() && !device(a),"stale generation");
      check(device(b)===stable && peer.frame()(),"peer after close");
      await stable.queue.onSubmittedWorkDone();
      check(devices.size===1 && live.size===1 && api.memory.buffer.byteLength===start,"retained resources");
      cycles++;
    } finally { stream.close(); view.close(); }
  }
  return {
    async batch(n) {
      while(n--) await cycle();
      return {cycles,frames,created,released,rejected,bytes:start};
    },
    async close() {
      await releaseDeferred();
      check(rejected===2*cycles,"late count");
      api.blood_free(state,sizeOfState+4);
      peer.close();
      await stable.lost;
      check(!devices.size && !live.size && created===released,"final cleanup");
      return {created,released,rejected};
    }
  };
}
