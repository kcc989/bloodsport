import {commandDevice} from "./commands.js";

export async function variants(device,app,shader) {
  const records=await (await fetch("variants.json")).json();
  const compute=await (await fetch("sampling.wgsl")).text();
  let live=null,pixels;
  try {
    for(const {name,pins,size,available,refs,native} of records) {
      const owned=[];
      function alloc(n) {
        const p=app.blood_alloc(n,16)>>>0;
        if(!p) throw Error("Allocation failed");
        owned.push([p,n]);
        return p;
      }
      function put(bytes) {
        const p=alloc(bytes.length||1);
        new Uint8Array(app.memory.buffer,p,bytes.length).set(bytes);
        return [p,bytes.length];
      }
      async function read(ext,max) {
        const response=await fetch(name+"."+ext);
        if(!response.ok||Number(response.headers.get("Content-Length"))>max) throw Error("Fixture size");
        const bytes=new Uint8Array(await response.arrayBuffer());
        if(bytes.length>max) throw Error("Oversize fixture");
        return put(bytes);
      }
      try {
        const index=await read("index",4096),side=await read("side",1024);
        const keys=put(new TextEncoder().encode(JSON.stringify(pins)));
        const ops=alloc(288);
        await probe(device,app,[shader,compute],name,index,side,keys,size,available,refs,alloc,read);
        for(const prefer of [0,1,0]) {
          let next=commandDevice(device,"rgba8unorm",app,app.validate_mips,[shader]);
          try {
            const enabled=next.capabilities.bc1;
            const plan=(ptr,n)=>app.color_plan(...index,...side,...keys,0,+enabled,prefer,ptr,n,ops,9);
            const bc=enabled&&prefer&&available;
            const fmt=bc?"bc":"raw";
            const bytes=plan(ops,0);
            if(bytes!==(bc?size/8:size)) throw Error("Policy mismatch");
            const [data,n]=await read(fmt,bytes);
            if(n!==bytes||plan(data,n-1)) throw Error("Length mismatch");
            new Uint8Array(app.memory.buffer)[data]^=1;
            if(plan(data,n)) throw Error("Corrupt publication");
            if(bc&&app.color_plan(...index,...side,...keys,0,+enabled,0,ops,0,ops,9)!==size)
              throw Error("No raw retry available");
            if(live) {
              const still=(await live.read(1,256)).rgba;
              if(still.some((v,j)=>v!==pixels[j])) throw Error("Prior resource lost");
            }
            new Uint8Array(app.memory.buffer)[data]^=1;
            if(plan(data,n)!==n) throw Error("Digest mismatch");
            const status=await next.submitChecked(ops,9,data,n,null);
            if(!status.ok) throw Error(status.message);
            const out=(await next.read(1,256)).rgba;
            const taps=Float32Array.from(out,v=>v/255);
            const err=Math.max(...taps.map((v,j)=>Math.abs(v-refs[fmt][j])));
            console.log("Chromium",name,fmt,"enabled",enabled,"tap error",err);
            if(!(err<.012)) throw Error("Reference mismatch");
            if(native[fmt]&&taps.some((v,j)=>!(Math.abs(v-native[fmt][j])<.012)))
              throw Error("Native mismatch");
            live?.close();
            live=next;
            pixels=out;
            next=null;
          } finally {next?.close();}
        }
      } finally {for(const [p,n] of owned) app.blood_free(p,n);}
    }
  } finally {live?.close();}
}

// Exercise the current device before any ordinary draw with these blocks.
async function probe(device,app,shaders,name,index,side,keys,size,available,refs,alloc,read) {
  const ops=alloc(13*32),results=[],payloads={};
  const matches=(taps,ref)=>taps.every((v,j)=>Math.abs(v-ref[j])<.012);
  for(const order of [0,1,2,3]) {
    const gpu=commandDevice(device,"rgba8unorm",app,app.validate_mips,shaders);
    try {
      const enabled=gpu.capabilities.bc1;
      const eligible=enabled&&available;
      const passed=eligible&&results.length===3&&results.every(Boolean);
      const fmt=eligible&&(order!==3||passed)?"bc":"raw";
      const plan=(ptr,n)=>app.compute_plan(...index,...side,...keys,+enabled,order,+passed,ptr,n,ops,13);
      const bytes=plan(ops,0);
      if(bytes!==(fmt==="bc"?size/8:size)) throw Error("Unexpected probe format");
      payloads[fmt]??=await read(fmt,bytes);
      const [data,n]=payloads[fmt];
      if(n!==bytes||plan(data,n)!==bytes) throw Error("Bad probe payload");
      const mixed=order===1||order===2;
      const status=await gpu.submitChecked(ops,mixed?13:10,data,n,null);
      if(!status.ok) throw Error(status.message);
      const bytesOut=await gpu.readBuffer(6,0,80,80);
      const taps=new Float32Array(bytesOut.buffer,bytesOut.byteOffset,20);
      if(mixed) {
        const pixels=(await gpu.read(1,256)).rgba;
        if(!matches(Float32Array.from(pixels,v=>v/255),refs[fmt])) throw Error("Mixed fragment mismatch");
      }
      const ok=matches(taps,refs[fmt]);
      if((fmt==="raw"||order===3)&&!ok) throw Error("Selected compute path failed");
      if(order===3) console.log("Chromium probe",name,eligible?"BC1":"RGBA",results.join(","),"selected",fmt);
      results.push(ok);
    } finally {gpu.close();}
  }
}
