import {commandDevice} from "./commands.js";

function bilinear(data,offset,w,h,u,v,c,srgb) {
  const x=u*w-.5,y=v*h-.5;
  const read=(i,j)=>{
    const k=Math.max(0,Math.min(h-1,j))*w+Math.max(0,Math.min(w-1,i));
    const a=data[offset+4*k+c]/255;
    return !srgb||c===3?a:a<=.04045?a/12.92:((a+.055)/1.055)**2.4;
  };
  const row=j=>{
    const i=Math.floor(x);
    return (1-x+i)*read(i,j)+(x-i)*read(i+1,j);
  };
  const j=Math.floor(y);
  return (1-y+j)*row(j)+(y-j)*row(j+1);
}

async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("reader.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const adapter=await navigator.gpu.requestAdapter();
  const device=await adapter.requestDevice();
  console.log("WebGPU",adapter.info.description||adapter.info.architecture);
  const shader=await (await fetch("sampling.wgsl")).text();
  const cases=await (await fetch("cases.json")).json();
  for(const {name,info,size,count,digest,native} of cases) {
    const resources=[];
    function alloc(n) {
      const p=app.blood_alloc(n,16)>>>0;
      if(!p) throw Error("Allocation failed");
      resources.push([p,n]);
      return p;
    }
    const commands=commandDevice(device,"rgba8unorm",app,app.validate_mips,[shader]);
    device.pushErrorScope("validation");
    try {
      const pixels=new Uint8Array(await (await fetch(name+".bin")).arrayBuffer());
      const desc=alloc(32),input=alloc(pixels.length),out=alloc(size),ops=alloc(7*32);
      new Uint32Array(app.memory.buffer,desc,8).set(info);
      new Uint8Array(app.memory.buffer,input,pixels.length).set(pixels);
      if(app.sample_tile(desc,8,input,pixels.length,out,size,ops,7)!==count) throw Error(name+" cook");
      const bytes=new Uint8Array(app.memory.buffer,out,size).slice();
      const hash=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
      if(Array.from(hash,x=>x.toString(16).padStart(2,"0")).join("")!==digest) throw Error(name+" parity");
      if(!commands.submit(ops,7,out,size,null)) throw Error(name+" command validation");
      const read=await commands.readBuffer(1,0,count*80,count*80);
      const values=new Float32Array(read.buffer,read.byteOffset,count*20);
      const err=await device.popErrorScope();
      if(err) throw Error(err.message);
      let nativeError=0,parity=0;
      let w=info[4]+2*info[6],h=info[5]+2*info[6],offset=0,idx=0,worst=0;
      for(let l=0;l<count;l++) {
        for(const [u,v] of [[0,0],[1,1],[.5,.5],[.125,.375],[.75,.25]]) {
          for(let c=0;c<4;c++) {
            const expected=bilinear(bytes,offset,w,h,u,v,c,info[7]===1);
            nativeError=Math.max(nativeError,Math.abs(native[idx]-expected));
            parity=Math.max(parity,Math.abs(native[idx]-values[idx]));
            worst=Math.max(worst,Math.abs(values[idx++]-expected));
          }
        }
        offset+=w*h*4;
        w=Math.max(1,w>>1);h=Math.max(1,h>>1);
      }
      console.log(name,count*5,"taps, max absolute browser / native / parity",worst,nativeError,parity);
      if(!(Math.max(worst,nativeError,parity)<=2/255)) throw Error(name+" sampling mismatch");
    } finally {
      commands.close();
      for(const pair of resources.reverse()) app.blood_free(...pair);
    }
  }
  device.destroy();
}
run().then(()=>window.result="ok",err=>window.result=String(err));
