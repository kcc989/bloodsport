import {create} from "./engine.mjs";

function check(value){
  if(!value)throw Error("Geometry window assertion failed");
}

async function fetchBytes(url,size){
  const response=await fetch(url,{cache:"no-store"});
  check(response.ok && Number(response.headers.get("Content-Length"))===size);
  const bytes=new Uint8Array(await response.arrayBuffer());
  check(bytes.length===size);
  return bytes;
}

export async function run(manifest,windows){
  const engine=await create();
  const {api,alloc,pack}=engine;
  const specs=alloc(15),input=alloc(275),out=alloc(212),path=alloc(96),stats=alloc(9);
  const slots=[alloc(2),alloc(2)];
  const bytes=(ptr,n)=>new Uint8Array(api.memory.buffer,ptr,n);
  const floats=(ptr,n)=>[...new Float32Array(api.memory.buffer,ptr,n)];
  const results=[];
  let live=0;
  function inspect(){
    const routes=[];
    let n;
    for(const upper of [1,0]){
      n=api.lockgate_chunk_query(live,1,upper,path,96);
      routes.push([n,floats(path,3*(n < -10000 ? -10000-n : Math.max(n,0)))]);
    }
    if(n>0)check(api.lockgate_drive(.2,1.4,path,3*n,stats,9));
    return [routes,n>0 ? floats(stats,9) : []];
  }
  function receive(ids){
    check(ids.length<=5 && ids.reduce((n,i)=>n+manifest[i][1],0)<=1100);
    return Promise.all(ids.map(i=>fetchBytes("part-"+i+".bsc",manifest[i][1])));
  }
  try{
    const delayed=receive([1]);
    for(const [index,ids] of windows.entries()){
      const epoch=index+2;
      let size=0,recipe;
      if(ids.length){
        const parts=await receive(ids);
        new Uint32Array(api.memory.buffer,specs,ids.length*3).set(ids.flatMap(i=>manifest[i]));
        if(index===4){
          const held=JSON.stringify(inspect());
          const [old]=await delayed;
          bytes(input,old.length).set(old);
          bytes(out,848).fill(99);
          for(const active of [0,epoch])
            check(api.lockgate_chunks(active,1,7,specs,1,input,old.length,out,848)===-1);
          check(JSON.stringify(inspect())===held);
        }
        for(const part of parts){
          bytes(input+size,part.length).set(part);
          size+=part.length;
        }
        if(index===4){
          check(api.lockgate_chunks(epoch,epoch,8,specs,ids.length,input,size,out,848)===-1);
          bytes(input,size)[size-1]^=1;
          check(api.lockgate_chunks(epoch,epoch,7,specs,ids.length,input,size,out,848)===-4);
          check(bytes(out,848).every(v=>v===99) && JSON.stringify(inspect())===JSON.stringify(results[index-1][1]));
          bytes(input,size)[size-1]^=1;
        }
      }else recipe=await fetchBytes("full.bsn",1328);
      const start=performance.now();
      if(ids.length){
        const used=api.lockgate_chunks(epoch,epoch,7,specs,ids.length,input,size,out,848);
        check(used>0);
        recipe=bytes(out,used).slice();
      }
      const next=slots[index%2];
      check(api.lockgate_chunk_open(...pack(recipe),next,1));
      const previous=live;
      live=next;
      if(previous){
        check(api.lockgate_chunk_close(previous,1));
        check(api.lockgate_chunk_query(previous,1,0,path,96)===-4);
      }
      results.push([performance.now()-start,inspect(),engine.memoryBytes()]);
    }
    return results;
  }finally{if(live)api.lockgate_chunk_close(live,1)}
}
