import {init, Raw} from "recast-navigation";
import {navigationHost} from "./host.mjs";
import {recipeCache} from "./recipe.mjs";

function check(ok, message) {
  if (!ok) throw Error(message);
}

async function load(name, env={}) {
  const {instance} = await WebAssembly.instantiateStreaming(fetch(name), {env});
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}

async function bytes(name, length) {
  const response = await fetch(name, {cache:"no-store"});
  const data = new Uint8Array(await response.arrayBuffer());
  check(response.ok && data.length===length, name);
  return data;
}

export async function create() {
  check(WebAssembly.Suspending && WebAssembly.promising, "Chromium with JSPI required");
  await init();
  const solver = await load("solver.wasm");
  const nav = navigationHost(() => app.memory);
  const cache = recipeCache();
  let mesh=0, world=0, epoch=0, active=false, stats, mode;
  const view = (p,n) => new Uint8Array(app.memory.buffer,p,n);
  const app = await load("trip.wasm", {
    ...solver, ...nav.imports,
    bsp_world(...args) {
      check(!world,"world already live");
      world=solver.bsp_world(...args);
      return world;
    },
    bsp_close(id) {
      check(world===id && solver.bsp_close(id)===1,"world retirement");
      world=0;
      return 1;
    },
    bs_web_nav_release(key) {
      check(mesh===key && nav.imports.bs_web_nav_release(key)===1,"mesh retirement");
      mesh=0;
      cache.clear();
      return 1;
    },
    trip_stream(key,p,n,left,changes) {
      check(mesh===key,"wrong mesh");
      try {
        const next=cache.stream(nav,key,view(p,n),[[left,0],[left+1,0]],changes);
        check(next && next!==key,"mesh publication");
        mesh=next;
        const s=cache.stats();
        stats.tiles+=s.rasterized;
        stats.peakCache=Math.max(stats.peakCache,s.bytes);
        return next;
      } catch (error) {
        if (changes<2 && error instanceof RangeError) return 0;
        throw error;
      }
    },
    trip_tiles:key=>key===mesh ? cache.stats().tiles : -1,
    trip_rasterized:key=>key===mesh ? cache.stats().rasterized : -1,
    trip_receive:new WebAssembly.Suspending(async (generation,tick,offset,p,n)=>{
      const end=offset+n-1;
      let status=0, payload;
      try {
        const response=await fetch("pace/"+mode,{cache:"no-store",
          headers:{Range:"bytes="+offset+"-"+end},signal:AbortSignal.timeout(5000)});
        status=response.status;
        if (status!==206 || response.headers.get("Content-Range")!=="bytes "+offset+"-"+end+"/8"
            || Number(response.headers.get("Content-Length"))!==n) return 0;
        payload=new Uint8Array(await response.arrayBuffer());
      } catch (error) {
        if (error instanceof TypeError || error.name==="TimeoutError") return 0;
        throw error;
      } finally {
        stats.receipts.push([Number(generation),tick,offset,n,status,payload?.length===n]);
      }
      if (payload.length!==n) return 0;
      view(p,n).set(payload);
      return 1;
    })
  });
  const crossing=WebAssembly.promising(app.crossing);
  const allocations=[];
  function alloc(n) {
    const p=app.blood_alloc(n,16);
    check(p,"allocation");
    allocations.push([p,n]);
    return p;
  }
  const files=alloc(700), crc=alloc(20), first=alloc(8), trace=alloc(9600*4);
  const manifest=await (await fetch("manifest.json")).json();
  new Uint32Array(app.memory.buffer,crc,5).set(manifest);
  view(first,8).set(await bytes("normal.txt",8));

  async function run({pace="ok",chunk=2,changes=2,steps=2,stale=false,damage=false}={}) {
    check(!active,"overlapping trips");
    active=true;
    try {
      mode=pace;
      const delivery=++epoch;
      stats={tiles:0,peakCache:0,receipts:[]};
      // Requests can complete in any order. Publish in manifest order.
      const ids=[2,4,0,3,1];
      const incoming=Promise.all(ids.map(id=>bytes(id+".bsc",140)));
      if (stale) ++epoch;
      (await incoming).forEach((data,i)=>view(files+140*ids[i],140).set(data));
      if (damage) view(files,700)[60]^=1;
      // The browser adapter obtains replacement bytes only through trip_receive.
      const ticks=await crossing(epoch,delivery,files,700,crc,5,448,first,8,first,0,
                                8,chunk,changes,4,steps,trace,9600);
      check(!world && !mesh && cache.stats().bytes===0,"leaked world, mesh or tile cache");
      const raw=view(trace,Math.max(0,ticks)*32);
      const hash=await crypto.subtle.digest("SHA-256",raw);
      const digest=Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,"0")).join("");
      return {...stats,ticks,digest};
    } finally {
      active=false;
    }
  }
  return {run,trace:n=>Array.from(view(trace,n*32)),
    memory:()=>[app.memory.buffer.byteLength,solver.memory.buffer.byteLength,Raw.Module.HEAPU8.byteLength],
    close(){
      check(!active,"trip in progress");
      for (const [p,n] of allocations.splice(0)) app.blood_free(p,n);
      nav.closeAll();
      cache.clear();
    }};
}
