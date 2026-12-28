import {attach, Kind} from "./host.js";
import {litTarget, litShader} from "./lit.js";
import {play} from "./output.mjs";

const EVENT = {dropped:1, landed:2, perfect:4, ended:8, completed:16, restarted:32, settled:64};
const PHASE = {swing:0, fall:1, over:2, won:3};
const canvas = document.querySelector("canvas");
const el = id => document.getElementById(id);
const query = new URLSearchParams(location.search);
const demo = query.has("demo");
const life = new AbortController();
const listen = (node, name, fn) => node.addEventListener(name, fn, {signal:life.signal});
let app, device, renderer, detach, request, game = 0, opened = false;
const blocks = [];

function check(value, message) { if (!value) throw Error(message); return value; }
function alloc(bytes) {
  const ptr = check(app.blood_alloc(bytes, 16) >>> 0, "Not enough memory");
  blocks.push([ptr, bytes]);
  return ptr;
}
async function load(url, imports = {}) {
  const {instance} = await WebAssembly.instantiateStreaming(fetch(url), imports);
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}
function say(title, text = "") {
  const strong = document.createElement("strong");
  strong.textContent = title;
  el("message").replaceChildren(...(title ? [strong] : []), text);
}
function close(error) {
  if (life.signal.aborted) return;
  life.abort();
  cancelAnimationFrame(request);
  detach?.();
  if (opened) app.topple_close(game);
  for (const [ptr, bytes] of blocks) app.blood_free(ptr, bytes);
  renderer?.close();
  device?.destroy();
  audio?.close();
  if (error instanceof Error) { say("Topple stopped", error.message); console.error(error); }
}

// Sounds are made in code. The SDK adapter plays them.
let audio, thud, muted = localStorage.getItem("topple.muted") === "1";
const tones = new Map();
function render(seconds, fn) {
  const buffer = audio.createBuffer(1, Math.round(audio.sampleRate*seconds), audio.sampleRate);
  const data = buffer.getChannelData(0);
  for (let i = 0; i < data.length; i++) data[i] = fn(i/audio.sampleRate);
  return buffer;
}
function tone(hz) {
  if (!tones.has(hz)) tones.set(hz, render(0.7, t => Math.min(1, t*400)*Math.exp(-6*t)*
    (Math.sin(6.2832*hz*t) + 0.35*Math.sin(12.5664*hz*t))*0.6));
  return tones.get(hz);
}
// A browser starts audio only after the player does something.
function wake() {
  if (muted) return;
  audio ??= new AudioContext();
  if (audio.state === "suspended") audio.resume().catch(() => {});
  let low = 0;
  thud ??= render(0.22, t => {
    low += 0.12*((Math.random()*2 - 1) - low);
    return Math.exp(-20*t)*(0.8*Math.sin(6.2832*(95 - 120*t)*t) + low);
  });
}
function sound(make, gain, delay = 0) {
  if (!muted && audio?.state === "running") play(audio, make(), audio.currentTime + delay, gain);
}
const scale = [0,2,4,7,9,12,14,16,19,21,24];
const note = n => 330*2**(scale[Math.min(n, scale.length - 1)]/12);

let best = Number(localStorage.getItem("topple.best")) || 0;
function show(events) {
  const [score, slabs, streak, phase] = [0,1,2,3].map(i => app.topple_status(game, i));
  if (events & EVENT.landed) sound(() => thud, 0.55);
  if (events & EVENT.perfect) sound(() => tone(note(streak - 1)), 0.2);
  if (events & EVENT.ended) for (let i = 0; i < 4; i++) sound(() => thud, 0.7 - 0.12*i, 0.13*i);
  if (events & EVENT.completed) [0,2,4,7].forEach((n, i) => sound(() => tone(note(n)), 0.2, 0.12*i));
  if (events & EVENT.perfect) el("note").textContent = `Perfect ${streak > 1 ? `× ${streak}` : "+1"}. Tower locked`;
  else if (events & (EVENT.landed | EVENT.ended | EVENT.restarted)) el("note").textContent = "";
  if (events & (EVENT.ended | EVENT.completed)) {
    const record = score > best && !demo;
    if (record) localStorage.setItem("topple.best", best = score);
    say(events & EVENT.completed ? "Tower complete" : "It toppled",
      `${slabs} ${slabs === 1 ? "slab" : "slabs"}. ${record ? "That is a new best. " : ""}Press Space or tap to build again.`);
  }
  if (events & EVENT.dropped) say("");
  if (events & EVENT.restarted) say("", "Press Space or tap to drop the slab.");
  el("score").textContent = score;
  el("best").textContent = best ? `Best ${best}` : "";
  Object.assign(canvas.dataset, {score, slabs, phase, tick:app.topple_status(game, 4)});
}

const bits = new DataView(new ArrayBuffer(4));
function float(what) {
  bits.setUint32(0, app.topple_status(game, what));
  return bits.getFloat32(0);
}

async function start() {
  const adapter = await navigator.gpu?.requestAdapter();
  check(adapter, "This game needs a browser with WebGPU.");
  device = await adapter.requestDevice();
  const solver = await load("./solver.wasm");
  app = await load("./topple.wasm", {env:solver});
  check(app.topple_version() === 65536, "The game files do not match. Build them again.");
  const [appBytes, vertexCount, indexCount, boxes, viewBytes] = [0,1,2,3,4].map(i => app.topple_size(i));
  const index = alloc(indexCount*4), vertices = alloc(vertexCount*16), view = alloc(viewBytes);
  game = alloc(appBytes);
  check(app.topple_indices(index, indexCount) === 1, "The box data is not correct.");
  const code = await litShader();
  renderer = await litTarget(canvas, device, code,
    new Uint32Array(app.memory.buffer, index, indexCount).slice(), 8, boxes, 36, 4, {shadowSize:2048, cull:"none"});
  listen(device, "uncapturederror", e => close(Error(e.error.message)));
  device.lost.then(info => close(Error("The graphics device stopped: " + info.reason)));
  const seed = query.has("seed") ? Number(query.get("seed")) >>> 0 : crypto.getRandomValues(new Uint32Array(1))[0];
  opened = app.topple_open(game, seed) === 1;
  check(opened, "The physics world did not start.");

  const events = [];
  detach = attach(canvas, event => events.push(event), null, {manageSize:false});
  const mute = () => {
    el("sound").textContent = muted ? "Sound off" : "Sound on";
    el("sound").setAttribute("aria-pressed", String(!muted));
  };
  listen(el("sound"), "click", () => {
    muted = !muted;
    localStorage.setItem("topple.muted", muted ? "1" : "0");
    wake();
    mute();
    canvas.focus();
  });
  listen(window, "keydown", wake);
  listen(window, "pointerdown", wake);
  listen(window, "pagehide", e => { if (!e.persisted) close(); });
  mute();
  show(EVENT.restarted);
  canvas.focus();

  let active = document.hasFocus(), previous, debt = 0;
  function frame(now) {
    try {
      detach.pollPads();
      for (const {kind, a, b, device:id = 0, t_ns} of events.splice(0)) {
        if (kind === Kind.Focus || kind === Kind.Blur) { active = kind === Kind.Focus; previous = undefined; }
        check(app.topple_event(game, kind, a, b, Number(id), t_ns) >= 0, "The input failed.");
      }
      if (active || demo) debt += Math.min(6, (now - (previous ?? now))*0.06);
      previous = now;
      for (; debt >= 1; debt--) {
        if (demo && app.topple_status(game, 3) !== PHASE.fall && Math.abs(float(6)) < 0.06)
          app.topple_event(game, Kind.TouchDown, 0, 0, 0, t(now));
        const seen = app.topple_step(game);
        check(seen >= 0, "The physics step failed.");
        if (seen) show(seen);
        canvas.dataset.tick = app.topple_status(game, 4);
      }
      // Use the display density. It can change when the window moves.
      const ratio = Math.min(devicePixelRatio || 1, 3);
      const w = Math.round(canvas.clientWidth*ratio), h = Math.round(canvas.clientHeight*ratio);
      if (w && h) {
        const used = check(app.topple_draw(game, debt, w, h, vertices, vertexCount, view, 1), "The drawing failed.");
        const memory = app.memory.buffer;
        renderer.submit(w, h, new Uint8Array(memory, view, viewBytes), new Uint8Array(memory, vertices, used*16));
      }
      request = requestAnimationFrame(frame);
    } catch (error) { close(error); }
  }
  request = requestAnimationFrame(frame);
}
const t = now => BigInt(Math.round(now*1e6));
start().catch(close);
