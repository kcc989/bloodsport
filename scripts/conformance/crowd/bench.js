import {bridge,reader,modes} from "./solver.mjs";
import {litTarget} from "./lit.js";

const canvas = document.querySelector("canvas"), status = document.querySelector("output");
const params = new URLSearchParams(location.search);
const count = Number(params.get("frames") ?? 60), warmup = 12;
const requireValue = (ok, message) => { if (!ok) throw Error(message); };
const now = () => performance.now();
// Fingerprint the exact bytes sent to the GPU, independently of rasterization.
async function fingerprint(...parts) {
  const hash = await crypto.subtle.digest("SHA-256", await new Blob(parts).arrayBuffer());
  return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2,"0")).join("");
}

async function load(name) {
  const response = await fetch(name);
  requireValue(response.ok, "Missing " + name);
  return new Uint8Array(await response.arrayBuffer());
}

// Instrument only this benchmark's device and encoders. The SDK submits
// one compute pass followed by the depth-only and lit render passes.
function meter(device) {
  const querySet = device.createQuerySet({type:"timestamp", count:6});
  const resolved = device.createBuffer({size:48, usage:GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC});
  const result = device.createBuffer({size:48, usage:GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
  const create = device.createCommandEncoder.bind(device);
  let buffers = 0, textures = 0, writes = 0, bytes = 0;
  for (const key of ["createBuffer","createTexture"]) {
    const make = device[key].bind(device);
    device[key] = desc => {
      if (key === "createBuffer") buffers++; else textures++;
      return make(desc);
    };
  }
  const write = device.queue.writeBuffer.bind(device.queue);
  device.queue.writeBuffer = (buffer,offset,data,...rest) => {
    requireValue(rest.length === 0, "unexpected partial transfer");
    writes++;
    bytes += data.byteLength;
    write(buffer,offset,data);
  };
  device.createCommandEncoder = (...args) => {
    const encoder = create(...args);
    let next = 0;
    for (const key of ["beginComputePass","beginRenderPass"]) {
      const begin = encoder[key].bind(encoder);
      encoder[key] = (desc={}) => {
        const index = key === "beginComputePass" ? 0 : desc.colorAttachments.length ? 4 : 2;
        requireValue(index === next, "unexpected pass order");
        next += 2;
        return begin({...desc, timestampWrites:{
          querySet, beginningOfPassWriteIndex:index, endOfPassWriteIndex:index+1}});
      };
    }
    const finish = encoder.finish.bind(encoder);
    encoder.finish = () => {
      requireValue(next === 6, "missing pass");
      encoder.resolveQuerySet(querySet,0,6,resolved,0);
      encoder.copyBufferToBuffer(resolved,0,result,0,48);
      return finish();
    };
    return encoder;
  };
  return {
    reset() { buffers = textures = writes = bytes = 0; },
    async read() {
      await result.mapAsync(GPUMapMode.READ);
      const q = new BigUint64Array(result.getMappedRange());
      const ms = i => {
        requireValue(q[i+1] >= q[i], "backwards timestamp");
        return Number(q[i+1]-q[i])/1e6;
      };
      const costs = {skin_ms:ms(0), shadow_ms:ms(2), color_ms:ms(4), buffers, textures, writes, bytes};
      result.unmap();
      return costs;
    },
    close() { querySet.destroy(); resolved.destroy(); result.destroy(); },
  };
}

async function main() {
  requireValue(Number.isInteger(count) && count >= 3 && count <= 1100, "frames must be 3–1100");
  const quality = params.get("quality") ?? "reference", mode = params.get("mode") ?? "scalar";
  const scene = params.get("scene") ?? "original", scaled = scene !== "original";
  requireValue(!scaled || (["all","compact","tiered"].includes(scene) && mode === "bulk"),
    "200-body scenes require bulk mode");
  const n = scaled ? 200 : 50;
  const profiles = JSON.parse(new TextDecoder().decode(await load("profiles.json")));
  requireValue(Object.hasOwn(profiles,quality) && modes.includes(mode), "unsupported preset");
  const {width,height,shadow} = profiles[quality];
  document.querySelector("p").textContent = n+" dynamic bodies · 41 joints each · 60 Hz simulation · "+
    width+" × "+height+" · "+shadow+"² shadows · "+mode+" · "+scene;
  const adapter = await navigator.gpu?.requestAdapter();
  requireValue(adapter?.features.has("timestamp-query"), "WebGPU timestamp-query required");
  const {vendor, architecture, description, device:gpuName, isFallbackAdapter} = adapter.info;
  if (params.has("apple")) requireValue(/apple/i.test(vendor) && !isFallbackAdapter,
    "Apple GPU required. Software and other vendors are excluded.");
  const device = await adapter.requestDevice({requiredFeatures:["timestamp-query"]});
  let failure, target, meterData, started = false;
  device.addEventListener("uncapturederror", event => failure = event.error);
  const solver = (await WebAssembly.instantiate(await load("solver.wasm"))).instance.exports;
  const host = bridge(solver);
  const app = (await WebAssembly.instantiate(await load("app.wasm"), {env:host.env})).instance.exports;
  app.__wasm_call_ctors?.();
  const blocks = [];
  function alloc(size) {
    const p = app.blood_alloc(size,16) >>> 0;
    requireValue(p, "out of memory");
    blocks.push([p,size]);
    return p;
  }
  const block = (p,n) => new Uint8Array(app.memory.buffer,p,n);
  const size = app.crowd_size()*(n/50), state = alloc(size), travel = alloc(n*16);
  const ids = scaled ? alloc(n*4) : 0;
  let key = 0n;
  block(state,size).fill(0);
  try {
    started = !!app.crowd_open(state,n);
    requireValue(started && solver.crowd_requests() > 0, "solver setup");
    const mesh = await load("knight.glb"), source = alloc(mesh.length);
    const bind = alloc(10280*48), poses = alloc(120*64*48), indices = alloc(65536*4), counts = alloc(16);
    const view = alloc(112), vertices = alloc(64), joints = alloc(n*41*48);
    block(source,mesh.length).set(mesh);
    requireValue(app.rig_textured(source,mesh.length,50,bind,10280,poses,120*64,
      indices,65536,counts,4,0.8), "rig rejected");
    requireValue(app.crowd_allocs() > 0n, "Blood allocation counter inactive");
    const [nv,ni,nj] = new Uint32Array(app.memory.buffer,counts,3);
    requireValue(nv === 3716 && ni === 4148*3 && nj === 41, "unexpected geometry");
    if (scaled) {
      // Prepare the existing camera and ground once. The scaled scene
      // builds visual poses from the clip table each tick.
      requireValue(app.rig_batch(bind,nv,poses,120*nj,vertices,4,view,1,joints,50*nj,
        0,50,width,height,0.24,1,1,0), "camera setup");
      key = app.crowd_bake(source,mesh.length);
      requireValue(key, "palette bake");
    }
    const code = new TextDecoder().decode(await load("lit.wgsl"));
    target = await litTarget(canvas,device,code,new Uint32Array(app.memory.buffer,indices,ni+6),
      nv,n,ni,4,{joints:nj,bind:block(bind,nv*48),shadowSize:shadow,
        atlas:{width:1024,height:1024,rgba:await load("knight.rgba")}});
    meterData = meter(device);
    const sample = reader(host,app,state,travel,modes.indexOf(mode),n);
    const samples = [];
    const captures = [], inputs = [];
    for (let tick = 0; tick < warmup + count + 1; tick++) {
      const capture = tick === 0 || tick === warmup+count;
      const before = app.crowd_allocs(), rust = solver.crowd_requests();
      const memory = app.memory.buffer.byteLength + solver.memory.buffer.byteLength;
      host.reset();
      meterData.reset();
      const start = now();
      requireValue(app.crowd_advance(state,n), "solver failure");
      const advanced = now();
      requireValue(sample(tick), "contact or gather failure");
      const stepped = now();
      let active = 50, selected = stepped;
      if (scaled) {
        active = app.crowd_select(state,n,view,1,ids,n,Number(scene!=="all"));
        selected = now();
        requireValue(active === (scene==="all" ? 200 : 50), "visibility count");
        requireValue(app.crowd_pose(key,state,n,ids,active,joints,active*nj,tick,
          Number(scene==="tiered")), "sampled pose");
      } else {
        requireValue(app.rig_batch(bind,nv,poses,120*nj,vertices,4,view,1,joints,50*nj,
          Math.floor(tick*2.5)%120,50,width,height,0.24,1,1,0), "pose batch");
        requireValue(app.crowd_place(state,50,joints,50*nj), "root placement");
      }
      const posed = now();
      requireValue(new Uint32Array(app.memory.buffer,view+100,1)[0] === active, "unexpected culling");
      target.submit(width,height,block(view,112),block(vertices,64),block(joints,active*nj*48));
      const submitted = now();
      if (capture) {
        captures.push(canvas.toDataURL());
        let visible = [block(joints,active*nj*48)];
        if (scaled) {
          // Leave out hidden characters, so that all and compact can match.
          // The next tick selects again before it uses the view or IDs.
          const shown = app.crowd_select(state,n,view,1,ids,n,1), row = nj*48;
          const list = new Uint32Array(app.memory.buffer,ids,shown);
          visible = [list, ...Array.from(list, (id,i) => block(joints+(scene==="all" ? id : i)*row,row))];
        }
        inputs.push(await fingerprint(block(view,112),block(vertices,64),...visible));
      }
      const gpu = await meterData.read();
      const end = now();
      if (failure) throw failure;
      const progress = new Float32Array(app.memory.buffer,travel,n);
      for (let i=0; i<n; i++) {
        const slot = scaled ? (i*37)%200 : i;
        const expected = (2+(slot%10-4.5)*0.022)*(tick+1)/60;
        requireValue(Math.abs(progress[i]-expected)<0.02, "unexpected body travel");
      }
      if (tick >= warmup && !capture) {
        samples.push({...gpu, ...(scaled ? {active, selection_ms:selected-stepped,
          palette_ms:posed-selected} : {}), step_ms:advanced-start, read_ms:stepped-advanced,
          physics_ms:stepped-start, pose_ms:posed-stepped,
          simulation_ms:posed-start, encode_submit_ms:submitted-posed, synchronized_ms:end-start,
          solver_calls:host.calls, blood_allocs:Number(app.crowd_allocs()-before),
          rust_requests:solver.crowd_requests()-rust,
          wasm_growth:app.memory.buffer.byteLength+solver.memory.buffer.byteLength-memory});
      }
      if (tick%10 === 0) status.textContent = "Step "+(tick+1)+" / "+(warmup+count+1);
    }
    const report = {adapter:{vendor,architecture,description,gpuName,isFallbackAdapter},
      count,warmup,width,height,shadow,mode,quality,scene,bodies:n,vertices:nv,triangles:ni/3,joints:nj,
      initial_bytes:target.initialBytes, inputs_sha256:inputs, samples};
    status.textContent = "Completed "+count+" timed frames";
    document.querySelector("pre").textContent = JSON.stringify(samples.at(-1),null,2);
    const bytes = host.save(app,state,n);
    let binary = "";
    for (let i=0; i<bytes.length; i+=8192) binary += String.fromCharCode(...bytes.subarray(i,i+8192));
    return {report,captures,save:btoa(binary)};
  } finally {
    meterData?.close();
    target?.close();
    if (key) app.crowd_release(key);
    const closed = !started || app.crowd_close(state,n);
    for (const [p,n] of blocks) app.blood_free(p,n);
    device.destroy();
    requireValue(closed, "solver close failed");
  }
}

window.done = main().catch(error => { status.textContent = error.message; throw error; });
