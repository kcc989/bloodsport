import {init,Raw} from "recast-navigation";
import {navigationHost} from "./host.mjs";
import {bakeRecipe,recipeCache} from "./recipe.mjs";
import {steeringHost} from "./steering.mjs";


const bytes=async file=>(await fetch(file)).arrayBuffer();
async function load(file,env={}){
  const {instance}=await WebAssembly.instantiate(await bytes(file),{env});
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}
await init();
export async function create(callbacks={},works=false){
  let api;
  const nav=navigationHost(()=>api.memory);
  const avoid=await steeringHost(await bytes("avoid.wasm"),()=>api.memory);
  const solver=await load("solver.wasm");
  const cache=recipeCache();
  let open,blocked,current;
  function patch(key,closed,budget,selective,ptr,n){
    if(!blocked||n!==2)throw Error("Missing incremental recipe or metrics");
    const output=new Float32Array(api.memory.buffer,ptr,2);
    const start=performance.now();
    try {
      const mesh=cache.bake(closed?blocked:open,budget);
      const next=selective?nav.replaceSelective(key,mesh,cache):nav.replace(key,mesh);
      if(next)current=next;
      output[0]=(performance.now()-start)*1000;
      output[1]=cache.stats().rasterized;
      return next;
    } catch(error){
      if(budget!==0||error.message!=="Tile rasterization budget exceeded")throw error;
      return 0;
    }
  }
  function close(){cache.clear();nav.closeAll();avoid.close()}
  try {
    open=new Uint8Array(await bytes("lock.bsn"));
    blocked=works?new Uint8Array(await bytes("works.bsn")):null;
    api=await load("run.wasm",{
      lockgate_elapsed:()=>0,lockgate_checkpoint:()=>0,lockgate_topup:()=>0,lockgate_patch:patch,lockgate_submit:()=>0,lockgate_prepare:()=>0,...callbacks,
      ...solver,...nav.imports,...avoid.imports
    });
    current=nav.adopt(works?cache.bake(open):bakeRecipe(open));
    const alloc=n=>api.blood_alloc(n*4,16)>>>0;
    const replacement=async()=>nav.adopt(bakeRecipe(new Uint8Array(await bytes("next.bsn"))));
    const memoryBytes=()=>[api.memory.buffer.byteLength,solver.memory.buffer.byteLength,Raw.Module.HEAPU8.byteLength];
    const adoptRecipe=bytes=>nav.adopt(bakeRecipe(bytes));
    const streamRecipe=(source,key,bytes,cells,changes)=>source.stream(nav,key,bytes,cells,changes);
    const updateHeights=(source,key,bytes,budget,selective=false)=>source.heights(nav,key,bytes,budget,selective);
    return {api,adoptRecipe,streamRecipe,updateHeights,get key(){return current},memoryBytes,replacement,alloc,data:alloc(20000),stats:alloc(10),close};
  }catch(error){close();throw error}
}
