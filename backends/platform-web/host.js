// Stable wire values shared with platform_native.poll. Consumers own their event queue.
export const Kind = Object.freeze({
  Down: 1, Up: 2, Motion: 3, Blur: 4, Focus: 5, Resize: 6, Close: 7,
  Relative: 8, MouseDown: 9, MouseUp: 10, TouchDown: 11, TouchMove: 12,
  TouchUp: 13, PadAxis: 14, PadDown: 15, PadUp: 16, PadAdded: 17,
  PadRemoved: 18, Capture: 19,
  WheelPixel: 24, WheelLine: 25, WheelPage: 26, WheelStep: 27, TouchCancel: 28,
});
const keys = new Map([["Space", 44], ["Escape", 41], ["ArrowRight", 79],
  ["ArrowLeft", 80], ["ArrowDown", 81], ["ArrowUp", 82]]);
for (let i = 0; i < 26; i++) keys.set("Key" + String.fromCharCode(65 + i), 4 + i);

// Physical KeyboardEvent.code names, using SDL_Scancode values on the wire.
// Keep the default subset stable. Extra keys (including Tab) require opt-in.
const physical = new Map(keys);
function range(first, codes) {
  codes.forEach((code,i)=>physical.set(code,first+i));
}
range(30,Array.from("1234567890",n=>"Digit"+n));
range(40,["Enter","Escape","Backspace","Tab","Space","Minus","Equal","BracketLeft",
  "BracketRight","Backslash"]);
range(51,["Semicolon","Quote","Backquote","Comma","Period","Slash","CapsLock"]);
range(58,Array.from({length:12},(_,i)=>"F"+(i+1)));
range(70,["PrintScreen","ScrollLock","Pause","Insert","Home","PageUp","Delete","End",
  "PageDown","ArrowRight","ArrowLeft","ArrowDown","ArrowUp","NumLock","NumpadDivide",
  "NumpadMultiply","NumpadSubtract","NumpadAdd","NumpadEnter"]);
range(89,Array.from("1234567890",n=>"Numpad"+n));
range(99,["NumpadDecimal","IntlBackslash","ContextMenu","Power","NumpadEqual"]);
range(104,Array.from({length:12},(_,i)=>"F"+(i+13)));
range(224,["ControlLeft","ShiftLeft","AltLeft","MetaLeft","ControlRight","ShiftRight",
  "AltRight","MetaRight"]);

export function scancode(code) {
  return physical.get(code) ?? null;
}

function selectKeys(codes) {
  if (codes===undefined) return keys;
  if (!Array.isArray(codes)) throw new TypeError("Expected an array of KeyboardEvent codes");
  const selected=new Map();
  for (const code of codes) {
    const value=scancode(code);
    if (value===null) throw new RangeError("Unknown physical key");
    selected.set(code,value);
  }
  return selected;
}

export function capabilities(canvas) {
  return {
    display: !!window.screen,
    cursor: !!canvas.style,
    fullscreen: !!document.fullscreenEnabled && typeof canvas.requestFullscreen==="function" && typeof document.exitFullscreen==="function",
    capture: typeof canvas.requestPointerLock==="function" && typeof document.exitPointerLock==="function",
    gamepad: typeof navigator.getGamepads === "function",
    wheel: typeof window.WheelEvent === "function" && "onwheel" in canvas,
    visualViewport: !!window.visualViewport,
    maxTouchPoints: navigator.maxTouchPoints || 0,
    pointer: typeof window.PointerEvent === "function",
    pointerCapture: typeof canvas.setPointerCapture === "function" &&
      typeof canvas.releasePointerCapture === "function",
    observeResize: typeof window.ResizeObserver === "function",
    touch: typeof window.PointerEvent==="function" && navigator.maxTouchPoints > 0,
  };
}

// CSS pixels. Query at the application's frame boundary after zoom or keyboard changes.
export function viewport() {
  const v = window.visualViewport;
  return { width: v?.width ?? window.innerWidth, height: v?.height ?? window.innerHeight,
    left: v?.offsetLeft ?? 0, top: v?.offsetTop ?? 0, scale: v?.scale ?? 1,
    visual: !!v };
}

function wheelUnits(delta) {
  if (!Number.isFinite(delta)) return 0;
  return Math.max(-2147483648, Math.min(2147483647,
    Math.sign(delta) * Math.round(Math.abs(delta) * 256)));
}

// Sample standard controllers once at the caller's frame boundary. No implicit loop.
export function samplePads(previous, devices, send) {
  const seen = new Set();
  for (const pad of devices) {
    if (!pad || !pad.connected || pad.mapping !== "standard") continue;
    const id = pad.index;
    seen.add(id);
    // Reading optional output capabilities must not block input delivery.
    let motor;
    try { motor = pad.vibrationActuator; } catch { motor = undefined; }
    let old = previous.get(id);
    if (old && (old.name !== pad.id || old.motor !== motor || old.axes.length !== Math.min(pad.axes.length, 4) ||
                old.buttons.length !== pad.buttons.length)) {
      previous.delete(id);
      send(Kind.PadRemoved, 0, 0, id);
      old = null;
    }
    if (!old) send(Kind.PadAdded, 0, 0, id);
    const axes = pad.axes.slice(0, 4).map(v => Math.round(v * 32767));
    const buttons = pad.buttons.map(v => v.pressed);
    axes.forEach((v, i) => {
      if (v !== (old?.axes[i] ?? 0)) send(Kind.PadAxis, i, v, id);
    });
    buttons.forEach((v, i) => {
      if (v !== (old?.buttons[i] ?? false)) send(v ? Kind.PadDown : Kind.PadUp, i, 0, id);
    });
    previous.set(id, { name: pad.id, axes, buttons, motor });
  }
  for (const id of previous.keys()) {
    if (!seen.has(id)) {
      previous.delete(id);
      send(Kind.PadRemoved, 0, 0, id);
    }
  }
}

// A rejected event stays with the caller. No implicit dropping or motion merging.
// Ownership of an accepted event passes to this ring until take() or discard().
export function eventQueue(capacity) {
  if (!Number.isSafeInteger(capacity) || capacity < 1 || capacity > 1048576)
    throw new RangeError("Invalid input capacity");
  const slots = new Array(capacity);
  let head = 0, size = 0, peak = 0, full = 0, backward = 0, discarded = 0, latest = 0n;
  function take() {
    if (!size) return null;
    const event = slots[head];
    slots[head] = undefined;
    head = (head + 1) % capacity;
    size--;
    return event;
  }
  return {
    offer(event) {
      if (typeof event?.t_ns !== "bigint" || event.t_ns < 0n || event.t_ns > 0xffffffffffffffffn)
        throw new TypeError("Expected a u64 timestamp");
      if (event.t_ns < latest) { backward++; return "out-of-order"; }
      if (size === capacity) { full++; return "full"; }
      slots[(head + size) % capacity] = event;
      latest = event.t_ns;
      peak = Math.max(peak, ++size);
      return "accepted";
    },
    take,
    discard() {
      const n = size;
      while (size) take();
      discarded += n;
      return n;
    },
    pressure: () => ({capacity,pending:size,highWater:peak,fullAttempts:full,
      clockRejections:backward,discarded,oldestNs:size ? slots[head].t_ns : null}),
  };
}

// Absolute pointer offsets include ancestor CSS zoom in Chromium. The
// canvas logical dimensions already exclude it. DPR is a separate scale.
export function logicalPointer(canvas, event) {
  const zoom = canvas.currentCSSZoom || 1;
  return {x:Math.floor(event.offsetX / zoom), y:Math.floor(event.offsetY / zoom)};
}

// Only one fullscreen transition can own this document at a time.
let fullscreenBusy = false;

const mounted = new WeakSet();

export function attach(canvas, emit, config = null, options = {}) {
  if (mounted.has(canvas)) throw new Error("Canvas already attached");
  if (typeof emit!=="function") throw new TypeError("Expected an event callback");
  if (config) {
    if (options.manageSize===false) throw new TypeError("Configured size requires host sizing");
    for (const size of [config.width, config.height]) {
      if (!Number.isInteger(size) || size < 1 || size > 16384)
        throw new RangeError("Invalid logical canvas size");
    }
  }
  const keyMap = selectKeys(options.keyCodes);
  const lifetime = new AbortController();
  mounted.add(canvas);
  try {
    return mount(canvas,emit,config,options,lifetime,keyMap);
  } catch (error) {
    lifetime.abort();
    mounted.delete(canvas);
    throw error;
  }
}

function mount(canvas, emit, config, {coalesced=false, positions=false, manageSize=true}, lifetime, keyMap) {
  // The application can keep exclusive control of both CSS and backing pixels.
  // For configured canvases restore only dimensions still owned at teardown.
  const hadStyle = canvas.hasAttribute("style");
  const dimensions = ["width","height"].map(name=>({
    name,css:canvas.style[name],priority:canvas.style.getPropertyPriority(name),
    original:canvas.getAttribute(name),last:canvas.getAttribute(name),changed:false
  }));
  const setBacking = (axis,value) => {
    const {name}=axis;
    if (config && canvas.getAttribute(name)!==axis.last) return;
    if (canvas[name]===value) return;
    canvas[name]=value;
    axis.last=canvas.getAttribute(name);
    axis.changed=true;
  };
  const restoreSize = () => {
    if (!config) return;
    for (const {name,css,priority,written,original,last,changed} of dimensions) {
      if (canvas.style[name]===written && !canvas.style.getPropertyPriority(name)) {
        if (css) canvas.style.setProperty(name,css,priority);
        else canvas.style.removeProperty(name);
      }
      if (changed && canvas.getAttribute(name)===last) {
        if (original===null) canvas.removeAttribute(name);
        else canvas.setAttribute(name,original);
      }
    }
  };
  let cursorOverride = null, ownsFullscreen = false;
  const cursorOwned = () => cursorOverride && canvas.style.cursor===cursorOverride.written &&
    canvas.style.getPropertyPriority("cursor")==="";
  const restoreCursor = () => {
    if (cursorOwned()) {
      const {value,priority} = cursorOverride;
      if (value) canvas.style.setProperty("cursor",value,priority);
      else canvas.style.removeProperty("cursor");
    }
    cursorOverride = null;
  };
  const options = { signal: lifetime.signal };
  document.addEventListener("fullscreenchange", () => {
    if (document.fullscreenElement !== canvas) ownsFullscreen = false;
  }, options);
  const leaveFullscreen = async () => {
    if (ownsFullscreen && document.fullscreenElement === canvas) await document.exitFullscreen();
    ownsFullscreen = false;
  };
  const pads = new Map();
  const contacts = new Set(), pointers = new Set();
  // DOM buttons uses right=2, middle=4. DOM button and SDL use middle before right.
  const mouseBits = [1,4,2,8,16];
  let mouseId = null, mouseHeld = 0;
  const grab = id => {
    if (!capabilities(canvas).pointerCapture) return;
    try { canvas.setPointerCapture(id); pointers.add(id); }
    catch (error) { if (error.name !== "NotFoundError") throw error; }
  };
  const releasePointers = () => {
    for (const id of pointers) {
      try { canvas.releasePointerCapture(id); }
      catch (error) { if (error.name !== "NotFoundError") throw error; }
    }
    mouseHeld = 0;
    mouseId = null;
    pointers.clear();
    contacts.clear();
  };
  let parked = false, frozen = false, request = null;
  const suspended = () => options.signal.aborted || parked || frozen || document.hidden;
  let sequence = 0, last = 0n, focused = false, locked = false, releasing = false;
  let backward = 0;
  const nowNs = () => {
    const time = BigInt(Math.round(performance.now() * 1e6));
    if (time < last) backward++;
    else last = time;
    return last;
  };
  // No fallback to navigator.vibrate. Only the selected controller may respond.
  const pulses = new Map();
  const failure = error => ["SecurityError","NotAllowedError"].includes(error?.name) ? -3 :
    error?.name === "NotSupportedError" ? -2 : -1;
  function selected(id) {
    if (options.signal.aborted) return -4;
    if (!Number.isInteger(id) || id<0 || id>0xffffffff) return -6;
    if (!focused || suspended()) return -3;
    if (typeof navigator.getGamepads !== "function") return -2;
    try {
      const snapshot = pads.get(id);
      const pad = navigator.getGamepads()[id];
      if (!snapshot || !pad?.connected || pad.index!==id || pad.mapping!=="standard" ||
          pad.id!==snapshot.name || pad.vibrationActuator!==snapshot.motor) return -5;
      const motor = snapshot.motor;
      if (typeof motor?.playEffect!=="function" || typeof motor.reset!=="function" ||
          (motor.effects ? !motor.effects.includes("dual-rumble") : motor.type!=="dual-rumble")) return -2;
      return motor;
    } catch (error) { return failure(error); }
  }
  async function stopPulse(id) {
    const pulse = pulses.get(id);
    if (!pulse) return 1;
    pulses.delete(id);
    pulse.cancel(-7);
    try {
      const result = await pulse.motor.reset();
      return result==="complete" ? 1 : result==="preempted" ? -7 : -1;
    } catch (error) { return failure(error); }
  }
  detach.rumbleSupport = id => {
    const motor = selected(id);
    return typeof motor==="number" ? motor : 1;
  };
  detach.stopRumble = async id => {
    if (options.signal.aborted) return -4;
    if (pulses.has(id)) return stopPulse(id);
    return detach.rumbleSupport(id);
  };
  detach.rumble = async (id,strong,weak,ms) => {
    if (![strong,weak,ms].every(Number.isInteger) || strong<0 || weak<0 ||
        strong>65535 || weak>65535 || !(strong || weak) || ms<1 || ms>5000) return -6;
    const motor = selected(id);
    if (typeof motor==="number") return motor;
    const previous = pulses.get(id);
    const pulse = {motor};
    const cancelled = new Promise(resolve => { pulse.cancel=resolve; });
    try {
      const pending = motor.playEffect("dual-rumble", {
        duration:ms, startDelay:0, strongMagnitude:strong/65535, weakMagnitude:weak/65535
      });
      previous?.cancel(-7);
      pulses.set(id,pulse);
      const result = await Promise.race([pending,cancelled]);
      if (pulses.get(id)!==pulse || result==="preempted") return -7;
      return result==="complete" ? 1 : -1;
    } catch (error) {
      // A rejected replacement may leave the old pulse running.
      if (previous && pulses.get(id)===pulse) void stopPulse(id);
      return failure(error);
    }
    finally { if (pulses.get(id)===pulse) pulses.delete(id); }
  };
  const send = (kind, a = 0, b = 0, device = 0, position = null) => {
    if (options.signal.aborted) return;
    nowNs();
    if (kind===Kind.PadRemoved) void stopPulse(device);
    const message = { kind, a, b, device, t_ns: last, sequence: sequence++ };
    if (positions) message.position = position;
    emit(message);
  };
  const unlock = () => {
    if (request) request.cancelled = true;
    if ((request || locked) && document.pointerLockElement === canvas && !releasing) {
      releasing = true;
      document.exitPointerLock();
    }
  };
  const focus = () => {
    const next = document.activeElement === canvas && document.hasFocus() && !suspended();
    if (next === focused) return;
    focused = next;
    if (!focused) {
      unlock();
      releasePointers();
      samplePads(pads, [], send);
    }
    send(focused ? Kind.Focus : Kind.Blur);
  };
  for (const target of [window, canvas]) {
    target.addEventListener("focus", focus, options);
    target.addEventListener("blur", focus, options);
  }
  const visibility = () => {
    focus();
    if (!suspended()) measure();
  };
  document.addEventListener("visibilitychange", visibility, options);
  window.addEventListener("pagehide", () => { parked = true; visibility(); }, options);
  window.addEventListener("pageshow", () => { parked = false; visibility(); }, options);
  document.addEventListener("freeze", () => { frozen = true; visibility(); }, options);
  document.addEventListener("resume", () => { frozen = false; visibility(); }, options);
  // Identical models can reconnect at the same index between frame samples.
  window.addEventListener("gamepaddisconnected", event => {
    const {index,id} = event.gamepad;
    // A new model may already occupy the slot when an old disconnect arrives.
    if (pads.get(index)?.name === id && pads.delete(index)) send(Kind.PadRemoved, 0, 0, index);
  }, options);
  document.addEventListener("pointerlockchange", () => {
    const next = document.pointerLockElement === canvas;
    if (next) {
      // A lock obtained outside this attachment is never ours to release.
      if (!request) return;
      if (request.cancelled || !focused) {
        unlock();
        request = null;
        return;
      }
      request = null;
    }
    if (!next) releasing = false;
    if (locked === next) return;
    locked = next;
    send(Kind.Capture, Number(locked));
  }, options);
  document.addEventListener("pointerlockerror", () => {
    const failed = request && !request.cancelled;
    request = null;
    if (failed) send(Kind.Capture, -1);
  }, options);
  for (const [type, kind] of [["keydown", Kind.Down], ["keyup", Kind.Up]]) {
    canvas.addEventListener(type, event => {
      const code = keyMap.get(event.code);
      if (!focused || code === undefined) return;
      event.preventDefault();
      send(kind, code);
    }, options);
  }
  const cancelMouse = id => {
    if (mouseId!==id) return;
    const held=mouseHeld;
    mouseHeld=0;
    mouseId=null;
    for (let i=0; i<mouseBits.length && focused; i++)
      if (held & mouseBits[i]) send(Kind.MouseUp,i+1);
  };
  canvas.addEventListener("lostpointercapture", event => {
    pointers.delete(event.pointerId);
    cancelMouse(event.pointerId);
    if (contacts.delete(event.pointerId) && focused) {
      const {x,y} = logicalPointer(canvas,event);
      send(Kind.TouchCancel, x, y, event.pointerId);
    }
  }, options);
  canvas.addEventListener("wheel", event => {
    if (!focused || suspended() || event.ctrlKey) return;
    const kind = [Kind.WheelPixel, Kind.WheelLine, Kind.WheelPage][event.deltaMode];
    if (kind) send(kind, wheelUnits(event.deltaX), wheelUnits(event.deltaY));
  }, { ...options, passive: true });
  for (const type of ["pointerdown", "pointermove", "pointerup", "pointercancel"]) {
    canvas.addEventListener(type, event => {
      if (!focused && type !== "pointerdown") return;
      // Capture before focus or emit callbacks can change CSS or canvas size.
      const zoom = canvas.currentCSSZoom || 1;
      const x = Math.floor(event.offsetX / zoom), y = Math.floor(event.offsetY / zoom);
      const width = positions ? canvas.clientWidth : 0;
      const height = positions ? canvas.clientHeight : 0;
      const position = width && height ? {x,y,width,height} : null;
      if (type === "pointerdown") canvas.focus();
      if (!focused) return;
      if (event.pointerType==="mouse") {
        if (type==="pointercancel") { cancelMouse(event.pointerId); return; }
        // Pointer Events only emits down for the first button and up for
        // the last. Intermediate transitions arrive as moves with button set.
        const bit=mouseBits[event.button];
        if (type==="pointerdown") mouseId=event.pointerId;
        if (mouseId===event.pointerId && bit) {
          const down=type==="pointerdown" || (type==="pointermove" && !!(event.buttons & bit));
          const changed=!!(mouseHeld & bit)!==down;
          mouseHeld=down ? mouseHeld|bit : mouseHeld & ~bit;
          if (type==="pointermove" && changed) {
            send(down ? Kind.MouseDown : Kind.MouseUp,event.button+1,0,0,locked ? null : position);
            if (!focused || options.signal.aborted) return;
          }
        }
      }
      if (event.pointerType === "touch") {
        const id = event.pointerId;
        if (type === "pointerdown") {
          contacts.add(id);
          grab(id);
          send(Kind.TouchDown, x, y, id, position);
        } else if (contacts.has(id)) {
          if (type === "pointermove") send(Kind.TouchMove, x, y, id, position);
          else {
            contacts.delete(id);
            send(type === "pointercancel" ? Kind.TouchCancel : Kind.TouchUp, x, y, id, position);
          }
        }
      } else if (type === "pointermove") {
        // Between exitPointerLock and its acknowledgement deltas belong to the old mode.
        if (releasing) return;
        // Use either the underlying samples or the parent event, never both.
        const samples = coalesced ? event.getCoalescedEvents?.() : null;
        if (samples?.length) {
          for (const point of samples) {
            if (!focused || releasing || options.signal.aborted) break;
            if (locked) send(Kind.Relative, point.movementX, point.movementY);
            else {
              const sx = Math.floor(point.offsetX / zoom), sy = Math.floor(point.offsetY / zoom);
              send(Kind.Motion, sx, sy, 0, position && {x:sx,y:sy,width,height});
            }
          }
        } else if (locked) send(Kind.Relative, event.movementX, event.movementY);
        else send(Kind.Motion, x, y, 0, position);
      } else if (type === "pointerdown" || type === "pointerup") {
        if (!locked && type === "pointerdown") grab(event.pointerId);
        send(type === "pointerdown" ? Kind.MouseDown : Kind.MouseUp, event.button + 1, 0, 0, locked ? null : position);
      }
    }, options);
  }
  let measuredRatio = 0;
  const measure = () => {
    if (suspended()) return;
    const ratio = config?.high_dpi ? window.devicePixelRatio : 1;
    measuredRatio = ratio;
    const width = canvas.clientWidth, height = canvas.clientHeight;
    const pw = Math.round(width * ratio), ph = Math.round(height * ratio);
    if (manageSize) {
      setBacking(dimensions[0],pw);
      setBacking(dimensions[1],ph);
    }
    send(Kind.Resize, width, height);
  };
  const resize = capabilities(canvas).observeResize ? new ResizeObserver(measure) : null;
  function detach() {
    if (options.signal.aborted) return;
    const removeEmptyStyle = !hadStyle && (config || cursorOverride);
    restoreCursor();
    if (ownsFullscreen && !fullscreenBusy) {
      fullscreenBusy = true;
      leaveFullscreen().catch(() => {}).finally(() => { fullscreenBusy = false; });
    }
    lifetime.abort();
    resize?.disconnect();
    restoreSize();
    if (removeEmptyStyle && canvas.getAttribute("style")==="")
      canvas.removeAttribute("style");
    mounted.delete(canvas);
    unlock();
    for (const id of pulses.keys()) void stopPulse(id);
    pads.clear();
    releasePointers();
  }
  detach.requestFullscreen = async enabled => {
    if (options.signal.aborted) return -4;
    if (typeof enabled!=="boolean") return -1;
    if (fullscreenBusy) return -5;
    const current = document.fullscreenElement;
    if (current===canvas && !ownsFullscreen) return -5;
    if (enabled && current && current!==canvas) return -5;
    if (!capabilities(canvas).fullscreen) return 0;
    if ((current===canvas)===enabled) return 1;
    fullscreenBusy = true;
    try {
      if (enabled) {
        await canvas.requestFullscreen();
        ownsFullscreen = document.fullscreenElement===canvas;
        if (options.signal.aborted) { await leaveFullscreen(); return -4; }
      } else {
        await leaveFullscreen();
        if (options.signal.aborted) return -4;
      }
      return (document.fullscreenElement===canvas)===enabled ? 1 : -1;
    } catch { return options.signal.aborted ? -4 : -1; }
    finally { fullscreenBusy = false; }
  };
  // Keep the original 1 applied, 0 unsupported, -1 failed interface.
  detach.fullscreen = async enabled => Math.max(-1,await detach.requestFullscreen(enabled));
  detach.hideCursor = hidden => {
    if (options.signal.aborted || typeof hidden!=="boolean") return -1;
    if (!capabilities(canvas).cursor) return 0;
    if (!cursorOwned()) cursorOverride = {
      value:canvas.style.cursor,priority:canvas.style.getPropertyPriority("cursor")
    };
    cursorOverride.written = hidden ? "none" : "auto";
    canvas.style.setProperty("cursor",cursorOverride.written);
    if ((getComputedStyle(canvas).cursor==="none")!==Boolean(hidden)) {
      restoreCursor();
      return -1;
    }
    return 1;
  };
  detach.restoreCursor = () => {
    if (options.signal.aborted) return -1;
    restoreCursor();
    return 1;
  };
  // Baseline Screen does not enumerate monitors or request extra permissions.
  detach.monitor = (index = -1) => {
    if (options.signal.aborted) return {status:-1};
    if (!Number.isInteger(index) || index < -1) return {status:-2};
    if (index !== -1 || !capabilities(canvas).display) return {status:0};
    if (!(screen.width > 0 && screen.height > 0)) return {status:-1};
    return {status:1, words:Int32Array.of(-1, 0, screen.width, screen.height, 0,
                                         screen.availWidth, screen.availHeight)};
  };
  // Reconcile missed notifications at an application boundary. This samples
  // DOM focus only. It cannot detect an OS switch hidden by focus emulation.
  detach.refreshFocus = () => {
    if (options.signal.aborted) return false;
    focus();
    return !options.signal.aborted && focused;
  };
  detach.suspended = suspended;
  detach.nowNs = nowNs;
  detach.clockCorrections = () => backward;
  // A display scale change need not resize either the canvas CSS box or
  // the browser window. Apps can check before draining events each frame.
  detach.refreshScale = () => {
    if (!config?.high_dpi || suspended() || measuredRatio === window.devicePixelRatio) return false;
    measure();
    return true;
  };
  detach.metrics = () => {
    if (options.signal.aborted) return null;
    return Int32Array.of(-1, 0, window.screen?.width || 0, window.screen?.height || 0, 0, canvas.clientWidth,
      canvas.clientHeight, suspended() ? 0 : canvas.width, suspended() ? 0 : canvas.height, Number(focused),
      Number(document.fullscreenElement === canvas),
      Number(locked || getComputedStyle(canvas).cursor === "none"));
  };
  // Shared platform.pointer_state bits. The CSS preference survives pointer lock.
  // Pointer capture tracks drags outside the canvas. It cannot confine a cursor.
  detach.confine = enabled => options.signal.aborted ? -4 :
    typeof enabled!=="boolean" ? -1 : enabled ? -2 : 1;
  detach.pointerState = () => options.signal.aborted ? -1 :
    Number(getComputedStyle(canvas).cursor === "none") | (releasing ? 4 : locked ? 2 : request ? 4 : 0);
  detach.capture = async (gesture = null) => {
    if (gesture !== null && (!gesture.isTrusted || gesture.currentTarget !== canvas)) return false;
    if (!focused || suspended() || releasing || request || !capabilities(canvas).capture) return false;
    if (locked) return true;
    if (document.pointerLockElement) return false;
    const token = request = {cancelled:false};
    try {
      await canvas.requestPointerLock();
      if (token.cancelled || options.signal.aborted || !focused) {
        if (request === token || options.signal.aborted) unlock();
        return false;
      }
      // A void-returning host acknowledges later via pointerlockchange.
      return request === token || locked;
    } catch {
      if (request === token) {
        request = null;
        if (!token.cancelled) send(Kind.Capture, -1);
      }
      return false;
    }
  };
  detach.release = () => { if (!options.signal.aborted) unlock(); };
  let padAccess = 0;
  detach.controllers = ids => {
    if (options.signal.aborted) return -4;
    if (typeof navigator.getGamepads !== "function") return -2;
    if (padAccess < 0) return padAccess;
    if (!(ids instanceof Uint32Array)) return -1;
    if (ids.length >= pads.size) {
      let index = 0;
      for (const id of pads.keys()) ids[index++] = id;
    }
    return pads.size;
  };
  detach.pollPads = () => {
    if (!focused || options.signal.aborted) return false;
    if (typeof navigator.getGamepads !== "function") {
      samplePads(pads, [], send);
      return false;
    }
    let devices;
    try { devices = navigator.getGamepads(); }
    catch (error) {
      if (error.name === "SecurityError" || error.name === "NotAllowedError") padAccess = -3;
      else if (error.name === "InvalidStateError") padAccess = -1;
      else throw error;
      samplePads(pads, [], send);
      return false;
    }
    // A consumer callback throwing a DOMException is not a host permission error.
    padAccess = 0;
    samplePads(pads, devices, send);
    return true;
  };
  Object.defineProperty(detach,"signal",{value:lifetime.signal});
  try {
    if (config) for (const axis of dimensions) {
      axis.written = config[axis.name]+"px";
      canvas.style.setProperty(axis.name,axis.written);
    }
    resize?.observe(canvas);
    if (!resize || config?.high_dpi) window.addEventListener("resize", measure, options);
    if (!resize) queueMicrotask(measure);
    focus();
  } catch (error) {
    detach();
    throw error;
  }
  return detach;
}

// Observe an application-owned text control. Native editing, selection and
// focus stay with the DOM. Only transient insertions are forwarded, never the
// existing value of the control. Use the DOM input event for full editor state.
export function attachText(field, emit) {
  const textField = () => field instanceof HTMLTextAreaElement ||
    field instanceof HTMLInputElement && field.type === "text";
  if (!textField()) throw new TypeError("Expected a textarea or text input");
  const lifetime = new AbortController();
  const options = { signal: lifetime.signal };
  let composing = false, parked = false, frozen = false, last = 0n;
  const active = () => !lifetime.signal.aborted && !parked && !frozen && textField() &&
    !field.disabled && !field.readOnly && field.isConnected && !document.hidden &&
    document.hasFocus() && field.matches(":focus");
  const send = (kind, text) => {
    if (options.signal.aborted) return;
    const now = BigInt(Math.round(performance.now() * 1e6));
    if (now > last) last = now;
    emit({kind, text, t_ns:last});
  };
  const cancel = () => {
    if (!composing) return;
    composing = false;
    send("preedit", "");
  };
  field.addEventListener("compositionstart", () => {
    composing = active();
  }, options);
  field.addEventListener("compositionupdate", event => {
    if (!active()) { cancel(); return; }
    if (composing) send("preedit", event.data);
  }, options);
  field.addEventListener("compositionend", event => {
    if (!composing) return;
    cancel();
    if (active() && event.data) send("commit", event.data);
  }, options);
  field.addEventListener("input", event => {
    if (!active()) { cancel(); return; }
    if (!composing && !event.isComposing && event.inputType !== "insertFromComposition" &&
        event.data && event.inputType?.startsWith("insert")) send("commit", event.data);
  }, options);
  field.addEventListener("blur", cancel, options);
  document.addEventListener("freeze", () => { frozen=true; cancel(); }, options);
  document.addEventListener("resume", () => { frozen=false; }, options);
  window.addEventListener("blur", cancel, options);
  document.addEventListener("visibilitychange", () => { if (document.hidden) cancel(); }, options);
  window.addEventListener("pagehide", () => { parked = true; cancel(); }, options);
  window.addEventListener("pageshow", () => { parked = false; }, options);
  const detach = () => { composing = false; lifetime.abort(); };
  // No value read. The caller chooses whether to snapshot the same field.
  detach.selection = () => {
    if (!active()) return null;
    const start = field.selectionStart, end = field.selectionEnd;
    if (start === null || end === null) return null;
    return field.selectionDirection === "backward"
      ? {anchor:end,caret:start,composing} : {anchor:start,caret:end,composing};
  };
  return detach;
}

// One request per explicitly granted File. Pull one chunk at a time so a slow
// consumer never builds a queue. next() transfers the chunk to the application.
export function startSelected(file, limit) {
  return startSelectedAt(file, limit, 0);
}

// The byte budget covers the original file, even for a cached prefix.
export function startSelectedAt(file, limit, offset) {
  let terminal = null, active = null;
  if (typeof File !== "function" || typeof FileReader !== "function")
    terminal = -6;
  else if (!(file instanceof File) || !Number.isSafeInteger(limit) || limit < 0)
    terminal = -2;
  else if (file.size > limit) terminal = -9;
  else if (!Number.isSafeInteger(offset) || offset < 0 || offset > file.size) terminal = -14;
  else if (offset === file.size) terminal = 0;

  function stop(status) {
    if (terminal === null || status === -5) terminal = status;
    file = null;
    if (active) {
      const {reader, finish} = active;
      finish(terminal);
      reader.abort();
    }
  }
  async function next() {
    if (terminal !== null) return {status:terminal};
    if (active) return {status:-7};
    const end = Math.min(offset + 65536, file.size);
    return new Promise(resolve => {
      const reader = new FileReader();
      function finish(status, bytes) {
        if (active?.reader !== reader) return;
        reader.onload = reader.onerror = reader.onabort = null;
        active = null;
        if (status < 0) terminal = status;
        else {
          offset = end;
          if (offset === file.size) terminal = 0;
        }
        resolve(bytes ? {status, bytes} : {status});
      }
      function failed(error) {
        finish(error?.name === "NotAllowedError" || error?.name === "SecurityError" ? -4 :
               error?.name === "NotFoundError" ? -3 : -1);
      }
      active = {reader, finish};
      reader.onerror = () => failed(reader.error);
      reader.onabort = () => finish(-8);
      reader.onload = () => {
        const bytes = new Uint8Array(reader.result);
        if (bytes.length !== end - offset) finish(-1);
        else finish(bytes.length, bytes);
      };
      try { reader.readAsArrayBuffer(file.slice(offset, end)); }
      catch (error) { failed(error); }
    });
  }
  return {next, cancel:() => stop(-8), close:() => stop(-5)};
}

// Convenience collector. Only this caller allocates a full destination and
// publishes it after successful EOF. Preserve the original short-buffer ABI.
export async function readSelected(file, capacity, signal) {
  const request = startSelected(file, capacity);
  signal?.addEventListener("abort", request.cancel, {once:true});
  try {
    let bytes, offset = 0;
    for (;;) {
      if (signal?.aborted) return {status:-8};
      const chunk = await request.next();
      if (signal?.aborted) return {status:-8};
      if (chunk.status === -9) return {status:-16-file.size};
      if (chunk.status < 0) return {status:chunk.status};
      bytes ??= new Uint8Array(file.size);
      if (!chunk.status) return {status:offset, bytes};
      bytes.set(chunk.bytes, offset);
      offset += chunk.status;
    }
  } catch {
    return {status:-1};
  } finally {
    signal?.removeEventListener("abort", request.cancel);
    request.close();
  }
}

// Reopen only an application-supplied file handle. A File snapshot cannot
// follow edits. Never open a picker, request permission or install a timer.
export async function readCurrent(handle, capacity, signal) {
  if (signal?.aborted) return {status:-8};
  if (!Number.isSafeInteger(capacity) || capacity < 0) return {status:-2};
  if (handle?.kind !== "file" || typeof handle.getFile !== "function")
    return {status:-6};
  try {
    const file = await handle.getFile();
    if (signal?.aborted) return {status:-8};
    return await readSelected(file, capacity, signal);
  } catch (error) {
    if (signal?.aborted || error?.name === "AbortError") return {status:-8};
    if (error?.name === "NotFoundError") return {status:-3};
    if (error?.name === "NotAllowedError" || error?.name === "SecurityError")
      return {status:-4};
    if (error?.name === "NotSupportedError") return {status:-6};
    return {status:-1};
  }
}

// Snapshot an explicitly selected WebGPU adapter. Browsers do not expose a
// physical adapter inventory. A supported feature may be disabled on a device.
export function adapterInfo(adapter) {
  if (!adapter) return null;
  return Object.freeze({
    count:null,
    backend:"webgpu",
    fallback:adapter.info?.isFallbackAdapter ?? adapter.isFallbackAdapter ?? null,
    timestamps:adapter.features.has("timestamp-query")
  });
}

// Both adapters require a live activation. Picker UI may itself blur the page,
// so only clipboard results expire on blur. Freeze and pagehide revoke both.
function gestureGate(signal,invalidate) {
  let parked=false, frozen=false;
  window.addEventListener("pagehide",()=>{ parked=true; invalidate(); },{signal});
  window.addEventListener("pageshow",()=>{ parked=false; },{signal});
  document.addEventListener("freeze",()=>{ frozen=true; invalidate(); },{signal});
  document.addEventListener("resume",()=>{ frozen=false; },{signal});
  return event=>!signal.aborted && !parked && !frozen && event instanceof Event &&
    event.isTrusted && event.eventPhase!==0 &&
    (event.type==="click" || (event.type==="keydown" && !event.repeat)) &&
    navigator.userActivation?.isActive && !document.hidden && document.hasFocus();
}

// Explicit grant for a focused, secure document. Constructing the adapter
// does not query permissions, read text or launch a permission prompt.
export function attachClipboard() {
  let closed = false, busy = false, generation = 0;
  const lifetime = new AbortController();
  const invalidate = () => { generation++; };
  const options = {signal:lifetime.signal};
  window.addEventListener("blur", invalidate, options);
  const allowed=gestureGate(lifetime.signal,invalidate);
  document.addEventListener("visibilitychange", invalidate, options);
  function access() {
    const clipboard = !closed && window.isSecureContext && navigator.clipboard;
    return {read:typeof clipboard?.readText === "function",
            write:typeof clipboard?.writeText === "function"};
  }
  async function request(event, op, value) {
    if (closed) return {status:-5};
    if (busy) return {status:-7};
    const epoch = generation;
    try {
      if (!access()[op]) return {status:-6};
      if (!allowed(event)) return {status:-4};
      busy = true;
      const reading = op === "read";
      if (reading && (!Number.isSafeInteger(value) || value < 0 || value > 65536))
        return {status:-2};
      const text = reading ? await navigator.clipboard.readText() : value;
      if (closed) return {status:-5};
      if (epoch !== generation) return {status:-4};
      if (typeof text !== "string") return {status:-2};
      if (text.length > 65536) return {status:-9};
      if (/[\0\uD800-\uDFFF]/u.test(text)) return {status:-2};
      const bytes = new TextEncoder().encode(text);
      if (bytes.length > 65536) return {status:-9};
      if (reading) return bytes.length > value ? {status:-16-bytes.length} :
                                                {status:bytes.length, bytes};
      await navigator.clipboard.writeText(text);
      return {status:closed ? -5 : epoch !== generation ? -4 : bytes.length};
    } catch (error) {
      if (closed) return {status:-5};
      if (epoch!==generation) return {status:-4};
      return {status:["NotAllowedError","SecurityError"].includes(error?.name) ? -4 : -1};
    } finally { busy = false; }
  }
  return {
    access,
    read:(event,capacity)=>request(event,"read",capacity),
    write:(event,text)=>request(event,"write",text),
    close(){ closed = true; lifetime.abort(); }
  };
}

// Explicit exports only. No ambient directory, retained handles or silent
// fallback from a dismissed picker to a download. See platform.save_result.
export function attachExports() {
  let closed = false, busy = false, generation = 0;
  const lifetime = new AbortController();
  let selected = null;
  const invalidate = () => { generation++; selected = null; };
  const allowed=gestureGate(lifetime.signal,invalidate);
  const urls = new Set();
  function release(url) {
    if (urls.delete(url)) URL.revokeObjectURL(url);
  }
  function routes() {
    return {
      replace_existing: !closed && window.isSecureContext && typeof window.showOpenFilePicker === "function",
      save_picker: !closed && window.isSecureContext && typeof window.showSaveFilePicker === "function",
      download: !closed && "download" in document.createElement("a") &&
        typeof URL.createObjectURL === "function" && typeof URL.revokeObjectURL === "function"
    };
  }
  function validate(event,name,bytes) {
    if (closed) return -5;
    if (busy) return -7;
    if (!allowed(event)) return -4;
    if (!(bytes instanceof Uint8Array) || typeof name !== "string" || !name ||
        name.length > 255 || /[\\/:*?"<>|\x00-\x1f\uD800-\uDFFF]|[. ]$/u.test(name)) return -2;
    if (bytes.byteLength > 16777216) return -9;
    return 0;
  }
  function failure(error) {
    if (error?.name === "NotFoundError") return -3;
    if (error?.name === "AbortError") return -8;
    if (["SecurityError","NotAllowedError"].includes(error?.name)) return -4;
    if (error?.name === "NoModificationAllowedError") return -7;
    return -1;
  }
  function download(event,name,bytes) {
    const error = validate(event,name,bytes);
    if (error) return error;
    if (!routes().download) return -6;
    let url;
    try {
      const link = document.createElement("a");
      url = URL.createObjectURL(new Blob([bytes],{type:"application/octet-stream"}));
      urls.add(url);
      link.href = url;
      link.download = name;
      link.click();
      setTimeout(()=>release(url),1000);
      return -10; // Browser accepts a request. Completion is not observable.
    } catch (error) { release(url); return failure(error); }
  }
  // A fresh activation selects one existing file. Selection never writes.
  async function selectExisting(event,capacity) {
    const error = validate(event,"selection",new Uint8Array());
    if (error) return {status:error};
    if (selected) return {status:-7};
    if (!routes().replace_existing) return {status:-6};
    if (!Number.isSafeInteger(capacity) || capacity<0 || capacity>16777216) return {status:-2};
    busy = true;
    const ticket = generation;
    const stopped = () => closed ? -5 : ticket !== generation ? -8 : 0;
    try {
      const [handle] = await window.showOpenFilePicker({multiple:false});
      if (stopped()) return {status:stopped()};
      if (!handle || handle.kind!=="file" || typeof handle.createWritable!=="function")
        return {status:-6};
      const file = await handle.getFile();
      if (stopped()) return {status:stopped()};
      if (file.size>capacity) return {status:-9};
      const bytes = new Uint8Array(await file.arrayBuffer());
      if (stopped()) return {status:stopped()};
      selected = {handle,modified:file.lastModified,bytes};
      return {status:bytes.length,name:file.name,bytes:bytes.slice()};
    } catch (error) { return {status:stopped() || failure(error)}; }
    finally { busy=false; }
  }
  async function unchanged(selection) {
    const file = await selection.handle.getFile();
    if (file.size!==selection.bytes.length || file.lastModified!==selection.modified) return false;
    const now = new Uint8Array(await file.arrayBuffer());
    return selection.bytes.every((v,i)=>v===now[i]);
  }
  // Require another trusted activation for replacement, consume exactly once.
  async function replaceExisting(event,bytes) {
    if (!selected) return -5;
    const selection=selected;
    const error=validate(event,"replacement",bytes);
    if (error) { selected=null; return error; }
    selected=null;
    return commit(bytes,selection.handle.name,selection);
  }
  async function saveAs(event,name,bytes) {
    const error = validate(event,name,bytes);
    if (error) return error;
    if (!routes().save_picker) return -6;
    if (selected) return -7;
    return commit(bytes,name,null);
  }
  async function commit(bytes,name,selection) {
    busy = true;
    const ticket = generation;
    const stopped = () => closed ? -5 : ticket !== generation ? -8 : 0;
    let writer, committing=false;
    try {
      // Snapshot before any await, including possible WASM memory growth.
      const payload = new Blob([bytes],{type:"application/octet-stream"});
      const handle = selection?.handle ?? await window.showSaveFilePicker({suggestedName:name});
      if (selection) {
        if (handle.requestPermission) {
          const permission=await handle.requestPermission({mode:"readwrite"});
          if (stopped()) return stopped();
          if (permission!=="granted") return -4;
        }
        if (!await unchanged(selection)) return stopped() || -12;
      }
      if (stopped()) return stopped();
      writer = await handle.createWritable({keepExistingData:false,mode:"exclusive"});
      if (stopped()) return stopped();
      await writer.write(payload);
      if (stopped()) return stopped();
      if (selection && !await unchanged(selection)) return stopped() || -12;
      if (stopped()) return stopped();
      // Once submitted, report the actual close result even on later teardown.
      committing=true;
      await writer.close();
      writer = null;
      return payload.size;
    } catch (error) { return (!committing && stopped()) || failure(error); }
    finally {
      if (writer) { try { await writer.abort(); } catch { /* already closed */ } }
      busy = false;
    }
  }
  return {
    routes, download, saveAs, selectExisting, replaceExisting, cancel:invalidate,
    close() {
      closed = true;
      invalidate();
      lifetime.abort();
      for (const url of urls) release(url);
    }
  };
}
