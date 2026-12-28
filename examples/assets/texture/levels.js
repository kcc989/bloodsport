import {commandDevice} from "./commands.js";
import {startSelected} from "./host.js";

// File selection, scheduling and the current GPU resource belong to the app.
export async function selectedLevels(device,app,shader) {
  const {pin,records}=await (await fetch("selection.json")).json();
  const input=document.querySelector("input");
  if(!input.files.length) await new Promise(resolve=>input.onchange=resolve);
  const [index,...files]=input.files;
  let current=null,chunks=0;
  const alloc=n=>{
    const p=app.blood_alloc(n,16)>>>0;
    if(!p) throw Error("Allocation failed");
    return p;
  };
  async function read(file,cap,dst) {
    if(!file.size||file.size>cap) throw Error("File budget");
    const stream=startSelected(file,cap);
    let n=0;
    try {
      for(;;) {
        const {status,bytes}=await stream.next();
        if(!status) break;
        if(status<0||n+status>cap) throw Error("File read");
        new Uint8Array(app.memory.buffer,dst+n,status).set(bytes);
        n+=status;
        chunks++;
      }
      if(n!==file.size) throw Error("Incomplete level");
    } finally {stream.close();}
  }
  const expected=new TextEncoder().encode(JSON.stringify(pin));
  const meta=alloc(4096),key=alloc(expected.length),ops=alloc(224);
  try {
    await read(index,4096,meta);
    new Uint8Array(app.memory.buffer,key,expected.length).set(expected);
    for(const [i,{level,bytes,native}] of records.entries()) {
      const data=alloc(bytes);
      let pending=null;
      try {
        await read(files[i],bytes,data);
        const check=n=>app.selected_plan(meta,index.size,key,expected.length,level,data,n,ops,7);
        if(check(bytes-1)) throw Error("Truncated publication");
        new Uint8Array(app.memory.buffer)[data]^=1;
        if(check(bytes)) throw Error("Corrupt publication");
        if(current) {
          const still=await current.gpu.readBuffer(1,0,80,80);
          if(still.some((v,j)=>v!==current.pixels[j])) throw Error("Prior resource lost");
        }
        new Uint8Array(app.memory.buffer)[data]^=1;
        if(!check(bytes)) throw Error("Valid level rejected");
        pending=commandDevice(device,"rgba8unorm",app,app.validate_mips,[shader]);
        if(!pending.submit(ops,7,data,bytes,null)) throw Error("GPU plan rejected");
        const pixels=await pending.readBuffer(1,0,80,80);
        const actual=new Float32Array(pixels.buffer,pixels.byteOffset,20);
        if(actual.some((v,j)=>!(Math.abs(v-native[j])<1e-5))) throw Error("Level mismatch");
        current?.gpu.close();
        current={gpu:pending,pixels};
        pending=null;
        console.log("Published mip",level,bytes,"bytes after",chunks,"total chunks");
      } finally {
        pending?.close();
        app.blood_free(data,bytes);
      }
    }
  } finally {
    current?.gpu.close();
    app.blood_free(meta,4096);app.blood_free(key,expected.length);app.blood_free(ops,224);
  }
}
