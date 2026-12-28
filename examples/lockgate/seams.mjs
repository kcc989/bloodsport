import {create} from "./engine.mjs";
import {recipeCache} from "./recipe.mjs";

export async function replay(recipes,steps,packets){
  const engine=await create();
  const {api,alloc,adoptRecipe,updateHeights}=engine;
  const cache=recipeCache(),path=alloc(96),stats=alloc(9);
  const read=(ptr,n)=>[...new Float32Array(api.memory.buffer,ptr,n)];
  const data=recipes.map(r=>Uint8Array.from(r)),results=[];
  function inspect(key){
    const routes=[];
    let body=[];
    for(const level of [1,0]){
      const n=api.lockgate_chunk_query(key,level,path,96);
      routes.push([n,read(path,3*(n < -10000 ? -10000-n : Math.max(0,n)))]);
      if(!level && n===2){
        if(!api.lockgate_drive(.2,1.4,path,6,stats,9))throw Error("Crossing failed");
        body=read(stats,9);
      }
    }
    return [routes,body];
  }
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
    let live=updateHeights(cache,0,data[0],16);
    if(!live || cache.stats().rasterized!==16)throw Error("Initial bake failed");
    let held=inspect(live);
    for(const [id,budget,expected] of steps){
      const start=performance.now();
      let next=0;
      try{next=updateHeights(cache,live,data[id],budget)}
      catch(e){if(expected>=0 || !(e instanceof RangeError))throw e}
      const elapsed=performance.now()-start;
      if(expected<0){
        if(next || JSON.stringify(inspect(live))!==JSON.stringify(held))throw Error("Rollback failed");
        continue;
      }
      if(!next || cache.stats().rasterized!==expected || cache.stats().tiles!==16)
        throw Error("Unexpected dirty set "+JSON.stringify(cache.stats()));
      if(updateHeights(cache,live,data[0],16) || api.lockgate_chunk_query(live,0,path,96)!==-4)
        throw Error("Stale generation accepted");
      live=next;
      held=inspect(live);
      const fullStart=performance.now(),oracle=adoptRecipe(data[id]);
      const fullMs=performance.now()-fullStart;
      if(JSON.stringify(inspect(oracle))!==JSON.stringify(held))throw Error("Full bake mismatch");
      if(!api.lockgate_chunk_close(oracle))throw Error("Oracle release failed");
      results.push([held,elapsed,fullMs,cache.stats().bytes]);
    }
    return results;
  }finally{cache.clear();engine.close()}
}
