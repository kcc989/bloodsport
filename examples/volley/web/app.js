import {attach, Kind} from "./host.js";
import {bloomShaders, commandDevice} from "./commands.js";
import {play} from "./output.mjs";

const EVENT = {hit:1, returned:2, wall:4, scored:8, conceded:16, served:32, won:64, lost:128, ready:256};
const FAILED = 0x80000000;
const PHASE = {serve:0, play:1, point:2, won:3, lost:4};
const RIVALS = ["Pip", "Moss", "Rook", "Vesper", "Halo"];
const canvas = document.querySelector("canvas");
const el = id => document.getElementById(id);
const query = new URLSearchParams(location.search);
const demo = query.has("demo");
const life = new AbortController();
const listen = (node, name, fn) => node.addEventListener(name, fn, {signal:life.signal});
const store = {
  get(key) { try { return localStorage.getItem("volley." + key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem("volley." + key, value); } catch {} },
};
let app, device, graphics, detach, request, game = 0n, touch = false;
const blocks = [];

function check(value, message) { if (!value) throw Error(message); return value; }
function alloc(bytes) {
  const ptr = check(app.blood_alloc(bytes, 16) >>> 0, "Not enough memory");
  blocks.push([ptr, bytes]);
  return ptr;
}
function say(title, text = "") {
  const strong = document.createElement("strong");
  strong.textContent = title;
  el("message").replaceChildren(...(title ? [strong] : []), ...(text ? [text] : []));
}
function close(error) {
  if (life.signal.aborted) return;
  life.abort();
  cancelAnimationFrame(request);
  detach?.();
  graphics?.close();
  if (game) app.volley_close(game);
  for (const [ptr, bytes] of blocks) app.blood_free(ptr, bytes);
  device?.destroy();
  audio?.close();
  if (error instanceof Error) { say("Volley stopped", error.message); console.error(error); }
}

// The Blood code makes the sounds. The browser plays them.
let audio, muted = store.get("muted") === "1";
const clips = [];
// A browser starts audio only after the player does something.
function wake() {
  if (muted || !app) return;
  audio ??= new AudioContext();
  if (audio.state === "suspended") audio.resume().catch(() => {});
  if (clips.length) return;
  for (let i = 0; i < app.volley_size(2); i++) {
    const frames = app.volley_clip_frames(i), ptr = check(app.blood_alloc(frames*4, 16) >>> 0, "Not enough memory");
    check(app.volley_clip(i, ptr, frames), "A sound is not correct.");
    const buffer = audio.createBuffer(1, frames, 48000);
    buffer.copyToChannel(new Float32Array(app.memory.buffer, ptr, frames), 0);
    app.blood_free(ptr, frames*4);
    clips.push(buffer);
  }
}
function sound(flag, rally) {
  const clip = app.volley_cue(flag, rally);
  if (!clip || muted || audio?.state !== "running") return;
  const pan = audio.createStereoPanner();
  pan.pan.value = Math.max(-0.8, Math.min(0.8, app.volley_side(game)));
  pan.connect(audio.destination);
  play(audio, clips[clip - 1], audio.currentTime, app.volley_cue_gain(flag, rally), pan, app.volley_cue_pitch(flag, rally));
}

let best = Number(store.get("best")) || 0, highest = Number(store.get("level")) || 0;
const status = what => app.volley_status(game, what);
function show(events) {
  const [mine, its, level, phase, rally, longest, server] = [0,1,2,3,4,5,6].map(status);
  for (const flag of Object.values(EVENT)) if (events & flag) sound(flag, rally);
  const serve = touch ? "Tap" : "Click or press Space";
  if (events & EVENT.served) say("");
  if (events & (EVENT.scored | EVENT.conceded)) say(events & EVENT.scored ? "Your point" : "Missed");
  if (events & EVENT.ready || events < 0) {
    if (mine + its === 0) say(`Rival ${level + 1}: ${RIVALS[level]}`, `First to 5 points. ${server ? "" : serve + " to serve."} Hit the ball with the edge of the paddle to aim. Move while you hit it to bend it.`);
    else if (server) say("");
    else say("Your serve", serve + ". " + (its - mine > 0 ? "Your paddle is larger until you catch up." : ""));
  }
  if (events & EVENT.won) {
    if (!demo && level + 1 > highest) store.set("level", highest = Math.min(level + 1, RIVALS.length - 1));
    if (level === RIVALS.length - 1) say("You beat all five", `${serve} to play again from the first rival.`);
    else say(`You beat ${RIVALS[level]}`, `${serve} to play ${RIVALS[level + 1]}.`);
  }
  if (events & EVENT.lost) say(`${RIVALS[level]} wins`, `${serve} for another match.`);
  if (!demo && longest > best) store.set("best", best = longest);
  const digits = [mine, its].map(n => Object.assign(document.createElement("b"), {textContent:n}));
  if (events & ~EVENT.wall) el("score").replaceChildren(digits[0], Object.assign(document.createElement("i"), {textContent:":"}), digits[1]);
  const name = document.createElement("strong");
  name.textContent = RIVALS[level];
  el("info").replaceChildren(name, phase === PHASE.play && rally ? `Rally ${rally}` : best ? `Longest rally ${best}` : "");
  Object.assign(canvas.dataset, {mine, its, level, phase, rally});
}

async function read(file) {
  const reply = await fetch("./" + file);
  check(reply.ok, `The file ${file} is missing.`);
  return reply.text();
}

async function start() {
  const adapter = await navigator.gpu?.requestAdapter();
  check(adapter, "This game needs a browser with WebGPU.");
  device = await adapter.requestDevice();
  const [{instance}, shaders] = await Promise.all([
    WebAssembly.instantiateStreaming(fetch("./volley.wasm")),
    Promise.all([read("court.wgsl"), read("sparks.wgsl"), bloomShaders(read), read("text.wgsl")]),
  ]);
  app = instance.exports;
  app.__wasm_call_ctors?.();
  check(app.volley_version() === 65536, "The game files do not match. Build them again.");
  const opsMax = app.volley_size(0), bytes = app.volley_size(1);
  const ops = alloc(opsMax*32), data = alloc(bytes);
  const context = canvas.getContext("webgpu"), format = navigator.gpu.getPreferredCanvasFormat();
  context.configure({device, format});
  graphics = commandDevice(device, format, app, app.volley_validate, shaders.flat());
  listen(device, "uncapturederror", e => close(Error(e.error.message)));
  device.lost.then(info => close(Error("The graphics device stopped: " + info.reason)));
  const seed = query.has("seed") ? Number(query.get("seed")) >>> 0 : crypto.getRandomValues(new Uint32Array(1))[0];
  const level = query.has("level") ? Number(query.get("level")) - 1 : demo ? 0 : highest;
  game = check(app.volley_open(seed, level, Number(demo)), "The physics world did not start.");

  const events = [];
  detach = attach(canvas, event => events.push(event), null, {manageSize:false, coalesced:true, keyCodes:
    ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "KeyW", "KeyA", "KeyS", "KeyD", "Space", "Enter"]});
  if (!demo) detach.hideCursor(true);
  const mute = () => {
    el("sound").textContent = muted ? "Sound off" : "Sound on";
    el("sound").setAttribute("aria-pressed", String(!muted));
  };
  listen(el("sound"), "click", () => {
    muted = !muted;
    store.set("muted", muted ? "1" : "0");
    wake();
    mute();
    canvas.focus();
  });
  listen(window, "keydown", wake);
  listen(window, "pointerdown", e => { touch = e.pointerType === "touch"; wake(); });
  listen(window, "pagehide", e => { if (!e.persisted) close(); });
  mute();
  canvas.focus();
  touch = matchMedia("(pointer: coarse)").matches;
  show(EVENT.ready);

  let previous;
  function frame(now) {
    try {
      detach.pollPads();
      for (const {kind, a, b, device:id = 0, t_ns} of events.splice(0)) {
        if (kind === Kind.Blur || kind === Kind.Focus) canvas.dataset.active = kind === Kind.Focus;
        check(app.volley_event(game, kind, a, b, Number(id), t_ns) >= 0, "The input failed.");
      }
      const seen = app.volley_advance(game, (now - (previous ?? now))/1000) >>> 0;
      previous = now;
      check(seen !== FAILED, "The physics step failed.");
      if (seen) show(seen);
      canvas.dataset.tick = status(7);
      const ratio = Math.min(devicePixelRatio || 1, 2);
      const w = Math.round(canvas.clientWidth*ratio), h = Math.round(canvas.clientHeight*ratio);
      if (w && h) {
        if (canvas.width !== w) canvas.width = w;
        if (canvas.height !== h) canvas.height = h;
        const count = check(app.volley_plan(game, w, h, ops, opsMax, data, bytes/4), "The drawing failed.");
        check(graphics.submit(ops, count, data, bytes, context.getCurrentTexture().createView(), w, h), "The graphics commands were refused.");
      }
      request = requestAnimationFrame(frame);
    } catch (error) { close(error); }
  }
  request = requestAnimationFrame(frame);
}
start().catch(close);
