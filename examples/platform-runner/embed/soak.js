import {mountGPU} from "./gpu.js";
import {startSelected} from "./host.js";

function check(condition,label) { if(!condition) throw Error(label); }
const tick=()=>new Promise(resolve=>requestAnimationFrame(resolve));

export async function setup({api,canvases:[a,b]},file) {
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
  const gpu={
    getPreferredCanvasFormat:()=>navigator.gpu.getPreferredCanvasFormat(),
    async requestAdapter(){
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
  check(file.size===size && (await startSelected(file,size-1).next()).status===-9,"budget");
  const peer=mountGPU(tracked,b,"J3",code,gpu);
  check(await peer.retry(),peer.state().detail);
  const device=c=>c.getContext("webgpu").getConfiguration()?.device;
  const stable=device(b);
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
      let offset=0, eof=false;
      for(let i=0;i<24;i++){
        const read=eof ? null : stream.next();
        await tick();
        a.dispatchEvent(new KeyboardEvent(i%2 ? "keyup":"keydown",{code:"KeyK"}));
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
        check(view.frame()() && peer.frame()(),"draw");
        frames++;
      }
      check(eof && offset===size,"complete read");
      check(view.state().presses===12 && !view.state().held && !view.state().full,"input");
      check(!peer.state().presses && !peer.state().full,"peer isolation");
      const stale=view.frame(),old=device(a);
      await old.queue.onSubmittedWorkDone();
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
      return {cycles,frames,created,released,bytes:start};
    },
    async close() {
      peer.close();
      await stable.lost;
      check(!devices.size && !live.size && created===released,"final cleanup");
      return {created,released};
    }
  };
}
