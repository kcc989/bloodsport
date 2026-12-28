const bytes=async file=>(await fetch(file)).arrayBuffer();
async function load(file,env={}){
  const {instance}=await WebAssembly.instantiate(await bytes(file),{env});
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}

// The simulation and its navigation are one Blood module. Only the physics
// solver is separate. A page can supply the audio and scheduling callbacks.
export async function create(callbacks={}){
  const solver=await load("solver.wasm");
  const origin=performance.now();
  const api=await load("run.wasm",{
    lockgate_elapsed:()=>Math.floor((performance.now()-origin)*1000)>>>0,
    lockgate_checkpoint:()=>0,lockgate_topup:()=>0,lockgate_submit:()=>0,lockgate_prepare:()=>0,
    ...callbacks,...solver
  });
  const alloc=n=>api.blood_alloc(n*4,16)>>>0;
  let scratch=0,capacity=0;
  // Copy recipes to one shared buffer. Return an address and a byte count
  // for each one. They stay valid until the next call.
  function pack(...recipes){
    const sizes=recipes.map(r=>r.length+7&~7);
    const total=sizes.reduce((a,b)=>a+b,0);
    if(total>capacity){scratch=alloc(total/4);capacity=total}
    let at=scratch;
    return recipes.flatMap((recipe,i)=>{
      const ptr=at;
      new Uint8Array(api.memory.buffer,ptr,recipe.length).set(recipe);
      at+=sizes[i];
      return [ptr,recipe.length];
    });
  }
  const memoryBytes=()=>[api.memory.buffer.byteLength,solver.memory.buffer.byteLength];
  return {api,pack,memoryBytes,alloc,data:alloc(20000),stats:alloc(10)};
}
