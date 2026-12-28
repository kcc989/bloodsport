import {variants} from "./variants.js";
import {selectedLevels} from "./levels.js";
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
  await selectedLevels(device,app,shader);
  const fragment=await (await fetch("variants.wgsl")).text();
  await variants(device,app,fragment);
  const other=await navigator.gpu.requestAdapter();
  if(other.features.has("texture-compression-bc")) {
    const compressed=await other.requestDevice({requiredFeatures:["texture-compression-bc"]});
    try {await variants(compressed,app,fragment);} finally {compressed.destroy();}
  }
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
  await foliage(device,app);
  device.destroy();
}
run().then(()=>window.result="ok",err=>window.result=String(err));

async function foliage(device,app) {
  const shader=await (await fetch("card.wgsl")).text();
  const reference=await (await fetch("cards.json")).json();
  const source=new Uint8Array(await (await fetch("card.bin")).arrayBuffer());
  const hash=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),
    x=>x.toString(16).padStart(2,"0")).join("");
  const canvas=document.createElement("canvas");
  canvas.width=1240;canvas.height=580;
  document.body.style="margin:0";
  document.body.append(canvas);
  const ctx=canvas.getContext("2d");
  ctx.fillStyle="#091721";ctx.fillRect(0,0,1240,580);
  const label=(s,x,y,font="15px system-ui",color="#b0c6ce")=>{
    ctx.fillStyle=color;ctx.font=font;ctx.fillText(s,x,y);
  };
  label("Foliage coverage",32,50,"600 28px system-ui","#f0faf9");
  label("Bilinear sampling   /   Alpha ≥ 128 ÷ 255   /   128 × 128 projected pixels",32,82);

  for(const correct of [0,1]) {
    const commands=commandDevice(device,"rgba8unorm",app,app.validate_mips,[shader]);
    const allocated=[];
    function block(n) {
      const p=app.blood_alloc(n,16)>>>0;
      if(!p) throw Error("Allocation failed");
      allocated.push([p,n]);
      return p;
    }
    try {
      const p=block(source.length),ops=block(224),out=block(87380),stats=block(96);
      new Uint8Array(app.memory.buffer,p,source.length).set(source);
      if(app.card_plan(p,source.length,correct,out,87380,ops,7,stats,24)!==8) throw Error("Card plan");
      if(await hash(new Uint8Array(app.memory.buffer,out,87380).slice())!==reference[correct].digest)
        throw Error("Card bytes differ");
      device.pushErrorScope("validation");
      if(!commands.submit(ops,7,out,87380,null)) throw Error("Card submit");
      const bytes=await commands.readBuffer(1,0,524288,524288);
      const err=await device.popErrorScope();
      if(err) throw Error(err.message);
      if(await hash(bytes)!==reference[correct].pixels) throw Error("Native/WebGPU card readback mismatch");
      const y=160+correct*210;
      label(correct?"Adjusted":"Raw",22,y+65,"600 16px system-ui",correct?"#67dab2":"#ffd18f");
      for(let level=0;level<8;level++) {
        const x=122+level*138;
        const side=128>>level;
        if(!correct) label(side+" × "+side,x,135);
        const mask=ctx.createImageData(128,128);
        let count=0;
        for(let i=0;i<128*128;i++) {
          const hit=bytes[level*65536+4*i+3]>0;
          count+=Number(hit);
          mask.data.set(hit?(correct?[103,218,178,255]:[255,209,143,255]):[21,45,59,255],4*i);
        }
        if(!level&&!correct) label("Base  "+(count*100/16384).toFixed(2)+"%",1056,52,"600 18px system-ui","#67dab2");
        ctx.putImageData(mask,x,y);
        label((count*100/16384).toFixed(2)+"%",x,y+153);
      }
    } finally {
      commands.close();
      for(const pair of allocated.reverse()) app.blood_free(...pair);
    }
  }
  label("Pass masks from WebGPU readback. At 1 × 1 the whole card must pass or fail.",32,561);
  console.log("Native and browser card bytes and projected pixels matched");
}
