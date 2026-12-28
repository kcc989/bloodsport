import {mountGPU} from "./gpu.js";

function check(ok,label){ if(!ok) throw Error(label); }

export async function probe({api,canvases:[a,b]}) {
  const code=await (await fetch("./list.wgsl")).text();
  const start=api.memory.buffer.byteLength;
  const original=[a.outerHTML,b.outerHTML];
  const devices=new Set(), buffers=new Set(), textures=new Set();
  const undo=[];
  let created=0,peak=0;
  function wrap(proto,name,fn) {
    const original=proto[name];
    proto[name]=function(...args){return fn(this,()=>original.apply(this,args))};
    undo.push(()=>proto[name]=original);
  }
  // Count explicit releases separately from implicit device teardown.
  wrap(GPUAdapter.prototype,"requestDevice",async (_,call)=>{
    const device=await call();
    devices.add(device);
    created++;
    peak=Math.max(peak,devices.size);
    return device;
  });
  for(const [kind,set] of [["createBuffer",buffers],["createTexture",textures]]) {
    wrap(GPUDevice.prototype,kind,(_,call)=>{
      const obj=call();
      set.add(obj);
      return obj;
    });
  }
  for(const [type,set] of [[GPUDevice,devices],[GPUBuffer,buffers],[GPUTexture,textures]])
    wrap(type.prototype,"destroy",(obj,call)=>{set.delete(obj); return call()});

  const open=gpu=>mountGPU(api,a,"K4",code,gpu);
  const device=c=>c.getContext("webgpu").getConfiguration()?.device;
  const read=document.createElement("canvas");
  read.width=read.height=1;
  const ctx=read.getContext("2d",{willReadFrequently:true});
  function pixels(view,c,green) {
    check(view.frame()(),"submit "+JSON.stringify(view.state()));
    const sample=(x,y)=>{
      ctx.drawImage(c,x,y,1,1,0,0,1,1);
      return ctx.getImageData(0,0,1,1).data;
    };
    const middle=sample(c.width/2,c.height/2), corner=sample(1,1);
    check(middle[0]>240 && middle[2]<50 && corner[0]<10 &&
      Math.abs(corner[1]-green)<5 && Math.abs(corner[2]-128)<5,"pixels "+middle+" "+corner);
  }
  let left,right;
  try {
    left=open(null);
    check(!await left.retry() && left.state().status==="unsupported","unsupported");
    left.close();
    let fail=true;
    left=open({requestAdapter(){
      if(fail) throw Error("simulated denial");
      return navigator.gpu.requestAdapter();
    },getPreferredCanvasFormat:()=>navigator.gpu.getPreferredCanvasFormat()});
    check(!await left.retry() && left.state().status==="failed","failure");
    fail=false;
    right=mountGPU(api,b,"J3",code);
    const pending=left.retry();
    check(!await left.retry() && await pending && await right.retry(),"initial devices "+left.state().detail);
    const peer=device(b);
    pixels(right,b,0);
    a.focus();
    a.dispatchEvent(new KeyboardEvent("keydown",{code:"KeyK"}));
    a.dispatchEvent(new KeyboardEvent("keyup",{code:"KeyK"}));
    for(let i=0;i<8;i++) {
      pixels(left,a,255);
      const old=device(a), stale=left.frame();
      old.destroy();
      await old.lost;
      check(left.state().status==="lost" && !stale() && !device(a),"loss");
      check(devices.size===1 && buffers.size===5 && textures.size===1,"retirement");
      pixels(right,b,0);
      check(await left.retry() && !stale() && device(a)!==old && device(b)===peer,"retry");
      pixels(left,a,255);
      check(buffers.size===10 && textures.size===2,"resource bounds");
      left.close();
      check(!device(a) && !await left.retry(),"closed");
      left=open();
      check(await left.retry(),"remount");
      a.focus();
      a.dispatchEvent(new KeyboardEvent("keydown",{code:"KeyK"}));
      a.dispatchEvent(new KeyboardEvent("keyup",{code:"KeyK"}));
    }
    left.close();

    // Resolve an old device request after the canvas has a new owner.
    const adapter=await navigator.gpu.requestAdapter();
    let release,started;
    const barrier=new Promise(resolve=>started=resolve);
    left=open({requestAdapter:()=>({async requestDevice(){
      const d=await adapter.requestDevice();
      started();
      await new Promise(resolve=>release=resolve);
      return d;
    }}),getPreferredCanvasFormat:()=>navigator.gpu.getPreferredCanvasFormat()});
    const delayed=left.retry();
    await barrier;
    left.close();
    left=open();
    check(await left.retry(),"replacement");
    const owner=device(a);
    release();
    check(!await delayed && owner===device(a) && device(b)===peer,"late result");
    pixels(left,a,0);
    pixels(right,b,0);
    await Promise.all([peer.queue.onSubmittedWorkDone(),owner.queue.onSubmittedWorkDone()]);
    left.close(); right.close();
    check(!devices.size && !buffers.size && !textures.size && peak<=3,"teardown");
    check(original[0]===a.outerHTML && original[1]===b.outerHTML,"canvas changed");
    check(api.memory.buffer.byteLength===start,"WASM growth");
    return {created,peak,remaining:[devices.size,buffers.size,textures.size],bytes:start};
  } finally {
    left?.close(); right?.close();
    for(const restore of undo) restore();
  }
}
