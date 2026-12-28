import {create} from "./engine.mjs";

export async function replay(recipes,steps,packets){
  const engine=await create();
  const {api,alloc,pack}=engine;
  const path=alloc(96),stats=alloc(9),oracle=alloc(2);
  const read=(ptr,n)=>[...new Float32Array(api.memory.buffer,ptr,n)];
  const data=recipes.map(r=>Uint8Array.from(r)),results=[];
  function inspect(slot){
    const routes=[];
    let body=[];
    for(const level of [1,0]){
      const n=api.lockgate_chunk_query(slot,1,level,path,96);
      routes.push([n,read(path,3*(n < -10000 ? -10000-n : Math.max(0,n)))]);
      if(!level && n===2){
        if(!api.lockgate_drive(.2,1.4,path,6,stats,9))throw Error("Crossing failed");
        body=read(stats,9);
      }
    }
    return [routes,body];
  }
  const open=(recipe,slot)=>api.lockgate_chunk_open(...pack(recipe),slot,1);
  const close=slot=>api.lockgate_chunk_close(slot,1);
  const update=(slot,recipe,budget,out)=>api.lockgate_heights(slot,1,...pack(recipe),budget,out,1);
  let live=alloc(2),spare=alloc(2),opened=false;
  try{
    const specs=alloc(24),input=alloc(440),output=alloc(332);
    for(let index=0;index<4;index++){
      const selected=packets.slice(0,8);
      if(index){
        const part=packets[7+index];
        selected[part[0]-1]=part;
      }
      new Uint32Array(api.memory.buffer,specs,24).set(selected.flatMap(p=>p.slice(0,3)));
      new Uint8Array(api.memory.buffer,input,1760).set(selected.flatMap(p=>p[3]));
      if(api.lockgate_chunks(1,1,7,specs,8,input,1760,output,1328)!==1328)
        throw Error("Chunk assembly failed");
      const assembled=new Uint8Array(api.memory.buffer,output,1328).slice();
      if(!assembled.every((v,i)=>v===data[index][i]))throw Error("Recipe mismatch");
      data[index]=assembled;
    }
    opened=open(data[0],live);
    if(!opened)throw Error("Initial bake failed");
    let held=inspect(live);
    for(const [id,budget,expected] of steps){
      const start=performance.now();
      const count=update(live,data[id],budget,spare);
      const elapsed=performance.now()-start;
      if(count!==expected)throw Error("Unexpected dirty set "+[id,count,expected]);
      if(expected<0){
        if(JSON.stringify(inspect(live))!==JSON.stringify(held))throw Error("Rollback failed");
        continue;
      }
      [live,spare]=[spare,live];
      if(update(spare,data[0],16,oracle)!==-1 || api.lockgate_chunk_query(spare,1,0,path,96)!==-4)
        throw Error("Stale generation accepted");
      held=inspect(live);
      const fullStart=performance.now();
      if(!open(data[id],oracle))throw Error("Full bake failed");
      const fullMs=performance.now()-fullStart;
      if(JSON.stringify(inspect(oracle))!==JSON.stringify(held))throw Error("Full bake mismatch");
      if(!close(oracle))throw Error("Oracle release failed");
      results.push([held,elapsed,fullMs]);
    }
    return results;
  }finally{if(opened)close(live)}
}
