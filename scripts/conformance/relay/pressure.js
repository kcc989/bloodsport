// Application-owned stress test. No fixed engine loop or persisted solver IDs.
import {route, course, load} from "./app.js";
import {litTarget, litShader} from "./lit.js";
import {attach, Kind} from "./host.js";
import {play} from "./output.mjs";

const canvas = document.querySelector("canvas"), button = document.querySelector("button");
const label = document.querySelector("output"), progress = document.querySelector("#progress");
const count = 50, warm = 12, ticks = 72, width = 640, height = 360;
const now = () => performance.now();
function check(value, name) {
  if (!value) throw Error(name);
  return value;
}

function camera(out, angle) {
  const c = Math.cos(angle), s = Math.sin(angle);
  out.set([c,0,-s,2.65*height/width, -0.6*s,0.8,-0.6*c,2.65,
    -0.8*s,-0.6,-0.8*c,0.1, 5.6*s,4.5,5.6*c,30]);
}

function createWorld(s, world, points) {
  const insert = (kind,x,y,z,a,b,c) => check(s.bsp_insert(world,kind,1-kind,x,y,z,a,b,c,
    0,0,1,1,0,0,0,0,1,0), "insert");
  const floor = insert(0,0,-0.5,0,7,0.5,7);
  const token = check(s.bsp_gather_begin(world,count,13), "pose gather");
  const ids = Array.from({length:count}, (_,i) => {
    const id = insert(1,points[0][0]+(i%10-4.5)*0.43,0.21,
      points[0][1]+(Math.floor(i/10)-2)*0.43,0.21,0,0);
    check(s.bsp_gather_bind(world,token,i,id), "bind");
    return id;
  });
  function read() {
    const ptr = check(s.bsp_gather_read(world,token,count,13), "read");
    return new Float32Array(s.memory.buffer,ptr,count*13).slice();
  }
  let pose = read();
  const feet = new Uint8Array(count);
  function pair(a,b) {
    const result = s.bsp_pair(world,a,b);
    check(result === 1 || result === 2, "invalid contact");
    return result === 2;
  }
  return {
    feet,
    step(t) {
      // A shared moving attractor presses the group together at each bend.
      const f = t*(points.length-1)/ticks, k = Math.floor(f);
      const [x,z] = points[k].map((v,i) => v+(f-k)*(points[k+1][i]-v));
      for (let i=0; i<count; ++i) {
        const j = 13*i, dx = x-pose[j], dz = z-pose[j+2];
        const gain = 3 / Math.max(0.25,Math.hypot(dx,dz));
        // Exercise loss and reacquisition of support after warmup.
        const hop = i%10===0 && t>=20 && t<48;
        const vy = hop && t===20 && feet[i] ? 1.9 : pose[j+8];
        check(s.bsp_velocity(world,ids[i],hop ? -2 : dx*gain,vy,hop ? 0 : dz*gain), "velocity");
      }
      check(s.bsp_step(world,1/60,1), "step");
      pose = read();
      return pose;
    },
    contacts() {
      let pairs = 0;
      for (let i=0; i<count; ++i) {
        feet[i] = pair(floor,ids[i]);
        for (let j=0; j<i; ++j) pairs += pair(ids[i],ids[j]);
      }
      return pairs;
    },
    close() {
      check(s.bsp_gather_release(world,token), "release");
      check(!s.bsp_gather_read(world,token,count,13), "stale gather");
    },
  };
}

async function pressure(app, solver, points, angle) {
  const device = await check(await navigator.gpu.requestAdapter(),"WebGPU").requestDevice();
  const errors = [];
  device.addEventListener("uncapturederror", e => errors.push(e.error.message));
  let target, world;
  const blocks = [];
  function alloc(bytes) {
    const ptr = check(app.blood_alloc(bytes,16)>>>0,"allocation");
    blocks.push([ptr,bytes]);
    return ptr;
  }
  try {
    const glb = new Uint8Array(await (await fetch("./robot.glb")).arrayBuffer());
    const src = alloc(glb.length), bind = alloc(2048*48), poses = alloc(120*64*48);
    const indices = alloc(16384*4), counts = alloc(12), view = alloc(112), phases = alloc(4*count);
    new Uint8Array(app.memory.buffer,src,glb.length).set(glb);
    new Float32Array(app.memory.buffer,phases,count).fill(0);
    check(app.rig_load(src,glb.length,11,bind,2048,poses,120*64,indices,16384,counts,3),"rig");
    const [nv,ni,nj] = new Uint32Array(app.memory.buffer,counts,3);
    const board = course(points,nv,new Uint32Array(app.memory.buffer,indices,ni));
    const bytes = (nv*count+board.data.length)*16, vertices = alloc(bytes);
    target = await litTarget(canvas,device,await litShader(),board.indices,nv,count,ni,
      board.data.length,{shadowSize:256});
    world = check(solver.bsp_world(0,-9.81,0), "world");
    const sim = createWorld(solver,world,points);
    const audio = new OfflineAudioContext(1,48000*2,48000);
    const cue = audio.createBuffer(1,256,48000);
    cue.getChannelData(0).set([1,-0.5,0.25]);
    const trace = new Float32Array(ticks*(count*14+2)), samples = [];
    const cues = [];
    let baseline;
    for (let t=0; t<ticks; ++t) {
      const begin = now(), pose = sim.step(t), stepped = now();
      const pairs = sim.contacts(), probed = now();
      let starts = 0;
      for (let i=0; i<count; ++i) {
        // The next actor overwrites rig_frame's four temporary floor vertices.
        const offset = vertices+i*nv*16, j = i*13;
        check(app.rig_frame(bind,nv,poses,120*nj,offset,nv+4,view,1,
          (t+17*i)%120,1,width,height,0,1),"skin");
        const acquired = app.relay_support(offset,nv,phases,count,i,sim.feet[i],
          pose[j],pose[j+1],pose[j+2]);
        check(acquired>=0,"support");
        starts += acquired;
      }
      const skinned = now();
      if (starts) {
        play(audio,cue,t/60,Math.min(1,starts/10));
        cues.push(t);
      }
      const cued = now(), mem = app.memory.buffer;
      const data = new DataView(mem,vertices+nv*count*16);
      board.data.forEach(([x,y,z,rgb],i) => {
        data.setFloat32(i*16,x,true);
        data.setFloat32(i*16+4,y,true);
        data.setFloat32(i*16+8,z,true);
        data.setUint32(i*16+12,rgb,true);
      });
      camera(new Float32Array(mem,view,16),angle());
      new Uint32Array(mem,view+100,1)[0] = count;
      check(target.submit(width,height,new Uint8Array(mem,view,112),
        new Uint8Array(mem,vertices,bytes)), "submit");
      const sent = now();
      await device.queue.onSubmittedWorkDone();
      const end = now();
      const k = t*(count*14+2);
      trace.set(pose,k);
      trace.set(sim.feet,k+pose.length);
      trace.set([pairs,starts],k+count*14);
      // Untimed sole height check once the contact fade has settled.
      const xyz = new Float32Array(mem,vertices,nv*count*4);
      const phase = new Float32Array(mem,phases,count);
      let error = 0, planted = 0;
      for (let i=0; i<count; ++i) {
        if (phase[i]!==1) continue;
        let bottom = Infinity;
        for (let v=i*nv; v<(i+1)*nv; ++v) bottom = Math.min(bottom,xyz[4*v+1]);
        error = Math.max(error,Math.abs(bottom));
        planted++;
      }
      const heap = [app.memory.buffer.byteLength,solver.memory.buffer.byteLength];
      if (t===warm-1) baseline = heap;
      if (t>=warm) samples.push({physics:stepped-begin,contacts:probed-stepped,
        skinSupport:skinned-probed,audio:cued-skinned,submit:sent-cued,
        queue:end-sent,frame:end-begin,pairs,planted,error,starts,grounded:sim.feet.reduce((a,b)=>a+b),appGrowth:heap[0]-baseline[0],solverGrowth:heap[1]-baseline[1]});
      progress.textContent = (t+1)+" / "+ticks+" · "+pairs+" active pairs";
    }
    // Capture a separate untimed submission before the target is unconfigured.
    target.submit(width,height,new Uint8Array(app.memory.buffer,view,112),
      new Uint8Array(app.memory.buffer,vertices,bytes));
    const snapshot = canvas.toDataURL();
    canvas.style.background = "center/100% 100% url("+snapshot+")";
    window.snapshot = snapshot;
    await device.queue.onSubmittedWorkDone();
    sim.close();
    const pcm = (await audio.startRendering()).getChannelData(0);
    const peaks = cues.map(t => pcm[t*800]);
    check(trace.every(Number.isFinite) && !errors.length,errors.join() || "invalid trace");
    const hash = await crypto.subtle.digest("SHA-256",trace);
    return {trace:Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,"0")).join(""),
      cues,peaks,points,count,warm,ticks,nv,nj,bytes,samples,angle:angle()};
  } finally {
    target?.close();
    device.destroy();
    for (const [ptr,size] of blocks) app.blood_free(ptr,size);
    if (world) check(solver.bsp_close(world) && !solver.bsp_close(world),"world lifetime");
  }
}

const solver = await load("./solver.wasm");
const app = await load("./mission.wasm",{env:solver});
check(solver.bsp_gather_abi()===65536 && app.relay_abi()===65536,"ABI");
let angle = 0, held = new Set(), previous;
button.onclick = async () => {
  button.disabled = true;
  canvas.focus();
  label.textContent = "Running";
  try {
    const result = await pressure(app,solver,await route(),()=>angle);
    check(!previous || previous===result.trace,"Replay diverged");
    label.textContent = previous ? "Matched" : "Complete";
    previous = result.trace;
    window.result = result;
  } catch (error) {
    label.textContent = "Failed";
    console.error(error);
  } finally { button.disabled = false; }
};
const detach = attach(canvas,({kind,a,t_ns}) => {
  if (kind===Kind.Blur) held.clear();
  if (kind!==Kind.Down && kind!==Kind.Up) return;
  const bits = app.relay_key(a,Number(held.has(a)),kind,a,t_ns);
  if (bits&1) held.add(a); else held.delete(a);
  if (!(bits&2)) return;
  if (a===44) button.click();
  if (a===79 || a===80) angle += a===79 ? 0.35 : -0.35;
});
window.addEventListener("pagehide",detach,{once:true});
canvas.focus();
button.disabled = false;
label.textContent = "Ready";
