// Generated app code. The ordinary loop and controlled mode share one frame function.
export function register({app, adapter, target, canvas, ptr, clock, setClock, pointer, resetPointer}) {
  const controlled = new URLSearchParams(location.search).has("controlled");
  const inspector = !controlled && window.__bloodsportLocalInspector;
  const physics = ptr !== undefined;
  const snapshot = physics ? "launch.1.bbox3d.1" : "pointer.1";
  let closed = false, scale = 1, generation = 0, frames = 0, next, last, submitted, forced = 0;
  function restore() {
    if (!physics) {
      const saved = pointer();
      if (saved && ![saved.clientX, saved.clientY].every(Number.isFinite)) throw Error("Bad pointer");
      resetPointer(saved && {clientX:saved.clientX, clientY:saved.clientY});
      return;
    }
    if (app.launch_version() !== 65536) throw Error("Scene ABI mismatch");
    const copy = app.blood_alloc(8, 16) >>> 0;
    if (!copy) throw Error("Checkpoint allocation failed");
    let open = false;
    try {
      open = app.launch_resume(ptr, 2, copy, 2) === 1;
      if (!open) throw Error("Restore rejected");
      for (let axis = 0; axis < 6; axis++) {
        const before = app.launch_component(ptr, 2, axis);
        if (!Number.isFinite(before) || before !== app.launch_component(copy, 2, axis))
          throw Error("Restored motion differs");
      }
      if (app.launch_close(ptr, 2) !== 1) throw Error("Cannot retire world");
      const words = new Uint32Array(app.memory.buffer);
      words.copyWithin(ptr / 4, copy / 4, copy / 4 + 2);
      open = false;
    } finally {
      if (open) app.launch_close(copy, 2);
      app.blood_free(copy, 8);
    }
  }
  function apply(data) {
    if (data?.schema !== "triangle.content.1" || data.snapshot !== snapshot ||
        Object.keys(data.fields ?? {}).join() !== "scale" ||
        !Number.isFinite(data.fields.scale) || data.fields.scale < .25 || data.fields.scale > 1.25)
      throw Error("Incompatible triangle content");
    restore();
    scale = data.fields.scale;
    generation++;
    canvas.dataset.content = String(generation);
  }
  let loading = false;
  async function reload() {
    if (loading) return;
    loading = true;
    try {
      const response = await fetch("./content.json", {cache:"no-store"});
      if (!response.ok) throw Error("Content unavailable");
      const data = await response.json();
      if (closed) return;
      apply(data);
      delete canvas.dataset.rejected;
    } catch (e) {
      canvas.dataset.rejected = e.message;
      console.warn(e.message);
    } finally { loading = false; }
  }
  const key = e => { if (e.code === "KeyR" && !e.repeat) reload(); };
  if (!controlled && !inspector) window.addEventListener("keydown", key);
  const close = target.close.bind(target);
  target.close = () => { closed = true; window.removeEventListener("keydown", key); close(); };
  const submit = target.submit.bind(target);
  target.submit = (w, h, bytes) => {
    if (!controlled && !inspector && scale === 1) return submit(w, h, bytes);
    const copy = bytes.slice();
    const xy = new Float32Array(copy.buffer, 0, 6);
    const x = xy[0], y = (xy[1] + xy[3]) / 2;
    const expectedX = physics ? w / 2 : pointer()?.clientX ?? w / 2;
    let expectedY = pointer?.()?.clientY ?? h / 2;
    if (physics) expectedY = h * .9 - app.launch_height(ptr, 2) * Math.min(w,h) * .28;
    for (let i=0; i<6; i+=2) {
      xy[i] = x + (xy[i] - x) * scale;
      xy[i+1] = y + (xy[i+1] - y) * scale;
    }
    submit(w, h, copy);
    if (controlled) submitted = copy;
    last = {frame:++frames, width:w, height:h, x, y, radius:y-xy[1], error:Math.max(Math.abs(x-expectedX),
            Math.abs(y-expectedY)), scale, generation};
  };
  if (inspector) {
    const read = () => {
      if (closed || !last || last.generation !== generation) return null;
      return {schema:"triangle.content.1", snapshot, revision:generation, fields:{scale},
              observations:{frame:last.frame, radius:last.radius, x:last.x, y:last.y}};
    };
    const commit = (revision, data) => {
      if (closed || generation !== revision) return false;
      apply(data);
      return true;
    };
    window.bloodsportInspector = inspector.write ? {read, commit} : {read};
  }
  if (controlled) window.bloodsport = {
    renderer: adapter.info.description || adapter.info.architecture || adapter.info.vendor || "unknown",
    record: () => Array.from(submitted),
    savePointer() {
      if (physics) throw Error("Pointer ABI required");
      return {snapshot, frames, scale, generation,
        pointer:[pointer()?.clientX ?? 320, pointer()?.clientY ?? 200]};
    },
    motion() {
      return Array.from({length:14}, (_, axis) => app.launch_component(ptr, 2, axis));
    },
    saveSolver() {
      if (!physics || !frames) throw Error("No solver checkpoint available");
      const capacity = 1048576;
      const p = app.blood_alloc(capacity, 16) >>> 0;
      if (!p) throw Error("Save allocation failed");
      try {
        const n = app.launch_save(ptr, 2, p, capacity);
        if (!(n > 0 && n <= capacity)) throw Error("Save rejected");
        const bytes = new Uint8Array(app.memory.buffer, p, n);
        let raw = "";
        for (let i=0; i<n; i+=8192)
          raw += String.fromCharCode(...bytes.subarray(i, i+8192));
        return {snapshot, frames, generation, scale, ...clock(), data:btoa(raw)};
      } finally { app.blood_free(p, capacity); }
    },
    checkpoint(saved) {
      if (saved && physics) {
        if (frames || saved.snapshot !== snapshot || saved.data.length > 1398104)
          throw Error("Incompatible solver save");
        const raw = atob(saved.data);
        if (!raw.length || raw.length > 1048576) throw Error("Invalid save length");
        const p = app.blood_alloc(raw.length, 16) >>> 0;
        if (!p) throw Error("Load allocation failed");
        try {
          const dest = new Uint8Array(app.memory.buffer, p, raw.length);
          for (let i=0; i<raw.length; i++) dest[i] = raw.charCodeAt(i);
          if (app.launch_load(ptr, 2, p, raw.length) !== 1) throw Error("Solver rejected saved world");
        } finally { app.blood_free(p, raw.length); }
        setClock(saved);
        frames = saved.frames;
        generation = saved.generation;
        scale = saved.scale;
        return {snapshot, frames};
      }
      if (saved) {
        if (physics || frames || saved.snapshot !== snapshot ||
            !Number.isInteger(saved.frames) || saved.frames < 1 ||
            !Number.isInteger(saved.generation) || saved.generation < 0 ||
            !Number.isFinite(saved.scale) || saved.scale < .25 || saved.scale > 1.25 ||
            saved.pointer.length !== 2 || !saved.pointer.every(Number.isFinite))
          throw Error("Invalid pointer checkpoint");
        frames = saved.frames;
        generation = saved.generation;
        scale = saved.scale;
        resetPointer({clientX:saved.pointer[0], clientY:saved.pointer[1]});
      }
      restore();
      return {snapshot, frames};
    },
    step(command) {
      if ("content" in command) apply(command.content);
      forced = command.steps;
      const before = frames;
      const callback = next;
      next = null;
      callback(0);
      if (!next || frames !== before+1) throw Error("frame stalled");
      return {...last, tick:Number(document.querySelector("output")?.dataset.tick ?? frames)};
    }
  };
  return {
    schedule(fn) {
      if (!controlled) return requestAnimationFrame(fn);
      next = fn;
      return 0;
    },
    steps(realtime) { return controlled ? forced : realtime; }
  };
}
