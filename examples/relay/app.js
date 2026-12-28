import {init} from "recast-navigation";
import {generateSoloNavMesh} from "@recast-navigation/generators";
import {navigationHost} from "./host.mjs";
import {attach, Kind} from "./host.js";
import {litTarget} from "./lit.js";
import {play} from "./output.mjs";

const canvas = document.querySelector("canvas");
const label = document.querySelector("output");
const el = id => document.getElementById(id);
const life = new AbortController();
const listen = (node, event, fn) => node.addEventListener(event, fn, {signal:life.signal});
const requireOk = (value, message) => { if (!value) throw Error(message); };
let app, device, renderer, detach, request, state, audio, cue, opened = false;
const blocks = [];
function alloc(bytes) {
  const ptr = app.blood_alloc(bytes, 16) >>> 0;
  requireOk(ptr, "Allocation failed");
  blocks.push([ptr, bytes]);
  return ptr;
}
async function load(url, imports = {}) {
  const {instance} = await WebAssembly.instantiateStreaming(fetch(url), imports);
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}
function close(error) {
  if (life.signal.aborted) return;
  life.abort();
  cancelAnimationFrame(request);
  detach?.();
  if (opened) app.relay_close(state, 5);
  for (const [ptr, size] of blocks) app.blood_free(ptr, size);
  renderer?.close();
  device?.destroy();
  audio?.close();
  for (const button of document.querySelectorAll("button")) button.disabled = true;
  label.textContent = error?.message || "Closed";
}

// Three walkable strips form the course. Both stations sit in the back row.
async function route() {
  await init();
  const xyz = [], triangles = [];
  for (const [x,z,w,d] of [[0,0,4,6],[8,0,4,6],[0,6,12,4]]) {
    const i = xyz.length / 3;
    xyz.push(x,0,z, x,0,z+d, x+w,0,z+d, x+w,0,z);
    triangles.push(i,i+1,i+2,i,i+2,i+3);
  }
  const host = navigationHost(() => nav.memory);
  const nav = await load("./nav.wasm", {env:host.imports});
  const baked = generateSoloNavMesh(xyz, triangles, {cs:0.25,ch:0.125,walkableRadius:1,
    walkableHeight:4,walkableClimb:1,minRegionArea:0,mergeRegionArea:0,maxSimplificationError:0.1});
  requireOk(baked.success, "Route bake failed");
  const key = host.adopt(baked.navMesh);
  const ptr = nav.blood_alloc(408,16) >>> 0;
  try {
    requireOk(ptr, "Navigation allocation failed");
    new Float32Array(nav.memory.buffer,ptr,6).set([2,0,2,10,0,2]);
    const n = nav.bs_web_nav_query(key,1,0,1,ptr,6,ptr+24,96);
    requireOk(n >= 2 && n <= 32, "Route unavailable");
    const values = new Float32Array(nav.memory.buffer,ptr+24,n*3);
    return Array.from({length:n}, (_,i) => [(values[3*i]-6)*0.36,(values[3*i+2]-4)*0.36]);
  } finally {
    nav.bs_web_nav_close(key);
    if (ptr) nav.blood_free(ptr,408);
  }
}

// Receiver triangles share the rig's depth and shadow passes.
function course(points, base, casterIndices) {
  const data = [], indices = [...casterIndices];
  function strip(x,z,u,v,r,y,color) {
    const i = base + data.length, k = r/Math.hypot(u-x,v-z);
    const a = k*(z-v), b = k*(u-x);
    data.push([x+a,y,z+b,color],[u+a,y,v+b,color],[u-a,y,v-b,color],[x-a,y,z-b,color]);
    indices.push(i,i+1,i+2,i,i+2,i+3);
  }
  strip(-9,0,9,0,9,-0.05,0x273956);
  for (let i=1; i<points.length; ++i) {
    strip(...points[i-1],...points[i],0.26,-0.03,0x476782);
    strip(...points[i-1],...points[i],0.018,-0.016,0x7ae8cd);
  }
  points.forEach(([x,z],i) => {
    if (i > 0 && i < points.length-1) strip(x-0.26,z,x+0.26,z,0.26,-0.026,0x476782);
    const r = i === 0 || i === points.length-1 ? 0.32 : 0.08;
    strip(x-r,z,x+r,z,r,-0.01,i === points.length-1 ? 0xffad4f : 0x78ead4);
  });
  for (const x of [-0.075,0,0.075]) strip(x,0.64,x,1.16,0.027,0.005,0xff5949);
  return {data, indices:new Uint32Array(indices)};
}
function click() {
  if (audio?.state === "running" && cue) play(audio, cue, audio.currentTime, 0.18);
}
async function sound() {
  try {
    if (!audio) {
      audio = new AudioContext();
      cue = audio.createBuffer(1, Math.round(audio.sampleRate*0.06), audio.sampleRate);
      const samples = cue.getChannelData(0);
      for (let i=0; i<samples.length; i++) samples[i] = (Math.random()*2-1)*Math.exp(-6*i/samples.length);
    } else if (audio.state === "running") {
      await audio.suspend();
      el("sound").textContent = "Sound off";
      return;
    }
    await audio.resume();
    el("sound").textContent = "Sound on";
    click();
  } catch {
    el("sound").textContent = "Audio unavailable";
    el("sound").disabled = true;
  }
}

async function start() {
  const points = await route();
  const solver = await load("./solver.wasm");
  app = await load("./mission.wasm", {env:solver});
  requireOk(app.relay_abi() === 65536, "Unsupported relay ABI");
  const adapter = await navigator.gpu?.requestAdapter();
  requireOk(adapter, "WebGPU unavailable");
  device = await adapter.requestDevice();
  const glb = new Uint8Array(await (await fetch("./robot.glb")).arrayBuffer());
  const src = alloc(glb.length), bind = alloc(2048*48), poses = alloc(120*64*48);
  const indices = alloc(16384*4), counts = alloc(12), view = alloc(112);
  new Uint8Array(app.memory.buffer,src,glb.length).set(glb);
  requireOk(app.rig_load(src,glb.length,11,bind,2048,poses,120*64,indices,16384,counts,3), "Robot load failed");
  const [nv,ni,nj] = new Uint32Array(app.memory.buffer,counts,3);
  const board = course(points,nv,new Uint32Array(app.memory.buffer,indices,ni));
  const total = nv + board.data.length, vertices = alloc(total*16);
  renderer = await litTarget(canvas,device,await (await fetch("./lit.wgsl")).text(),
    board.indices,nv,1,ni,board.data.length);
  listen(device,"uncapturederror",e => close(e.error));
  device.lost.then(close);
  const path = alloc(points.length*8), size = points.length*2;
  new Float32Array(app.memory.buffer,path,size).set(points.flat());
  state = alloc(20);
  const slots = () => new Uint32Array(app.memory.buffer,state,5);
  let running, delivered, blocked, jump, previous, debt, dirty;
  function status() {
    label.textContent = delivered ? "Delivered" : running ? (blocked ? "Jump to cross" : "In transit") : slots()[3] ? "Paused" : "Ready";
    el("run").textContent = delivered ? "Again" : running ? "Pause" : slots()[3] ? "Resume" : "Start";
    el("jump").disabled = !running;
    el("progress").textContent = "Station " + Math.min(slots()[2],points.length) + " / " + points.length;
    canvas.dataset.tick = slots()[3];
    canvas.dataset.jumps = slots()[4];
  }
  function reset() {
    if (opened) requireOk(app.relay_close(state,5) === 1, "World close failed");
    slots().fill(0);
    opened = app.relay_open(state,5,path,size) === 1;
    requireOk(opened,"World creation failed");
    running = delivered = blocked = jump = false;
    previous = undefined;
    debt = 0;
    dirty = true;
    status();
  }
  function toggle() {
    if (delivered) reset();
    running = !running;
    jump = false;
    previous = undefined;
    status();
  }
  reset();
  const held = new Map();
  detach = attach(canvas, ({kind,a,t_ns}) => {
    if (kind === Kind.Resize) dirty = true;
    if (kind === Kind.Blur) held.clear();
    if (kind !== Kind.Down && kind !== Kind.Up) return;
    const bits = app.relay_key(a,held.get(a)||0,kind,a,t_ns);
    held.set(a,bits&1);
    if (bits&2) {
      if (a === 44) toggle();
      if (a === 13 && running) jump = true;
    }
  }, null, {manageSize:false}); // The frame loop owns the backing size.
  for (const id of ["run","jump","reset","sound"]) {
    const button = el(id);
    button.disabled = id === "jump";
    listen(button,"click",() => {
      canvas.focus();
      if (id === "run") toggle();
      if (id === "jump") jump = true;
      if (id === "reset") reset();
      if (id === "sound") sound();
    });
  }
  listen(window,"blur",() => { if (running) toggle(); });
  listen(window,"pagehide",() => close());
  canvas.focus();
  function draw(w,h) {
    requireOk(app.rig_frame(bind,nv,poses,120*nj,vertices,total,view,1,slots()[3]%120,1,w,h,0,1),"Pose failed");
    requireOk(app.relay_place(state,5,vertices,nv) === 1,"Placement failed");
    const mem = app.memory.buffer;
    const data = new DataView(mem,vertices+nv*16,board.data.length*16);
    board.data.forEach(([x,y,z,rgb],i) => {
      data.setFloat32(i*16,x,true);
      data.setFloat32(i*16+4,y,true);
      data.setFloat32(i*16+8,z,true);
      data.setUint32(i*16+12,rgb,true);
    });
    const camera = new Float32Array(mem,view,16);
    // Aim down toward the route, keeping both endpoints in view on narrow devices.
    const scale = Math.min(w*1.24,h*2.15);
    camera.set([1,0,0,scale/w, 0,0.8,-0.6,scale/h, 0,-0.6,-0.8,0.1, 0,2.3,2.6,30]);
    renderer.submit(w,h,new Uint8Array(mem,view,112),new Uint8Array(mem,vertices,total*16));
  }
  function frame(now) {
    try {
      // Draw at display density. Check each frame, since zoom or a move to
      // another display can change the ratio without a CSS resize.
      const ratio = Math.min(devicePixelRatio || 1, 3);
      const w = Math.round(canvas.clientWidth*ratio), h = Math.round(canvas.clientHeight*ratio);
      if (canvas.width !== w || canvas.height !== h) dirty = true;
      if (running && w && h) {
        debt += Math.min(8, (now-(previous ?? now))*0.06);
        while (debt >= 1 && running) {
          const corner = slots()[2], hops = slots()[4];
          const result = app.relay_step(state,5,path,size,Number(jump));
          requireOk(result > 0,"Solver step failed");
          jump = false;
          debt -= 1;
          if (corner !== slots()[2] || hops !== slots()[4]) click();
          blocked = result === 3;
          if (blocked) { debt = 0; break; }
          if (result === 2) { running = false; delivered = true; }
          dirty = true;
        }
        status();
      }
      previous = now;
      if (dirty && w && h) { draw(w,h); dirty = false; }
      request = requestAnimationFrame(frame);
    } catch (error) { close(error); }
  }
  request = requestAnimationFrame(frame);
}
export {route, course, load};
if (el("run")) start().catch(close);
