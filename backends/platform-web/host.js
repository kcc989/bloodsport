// Bind only while the caller owns this canvas. SDL scancodes for the proof's keys.
const keys = new Map([["Space", 44], ["Escape", 41]]);

export function attach(canvas, emit) {
  const lifetime = new AbortController();
  const options = { signal: lifetime.signal };
  const send = (kind, a = 0, b = 0) =>
    emit({ kind, a, b, t_ns: BigInt(Math.round(performance.now() * 1e6)) });
  for (const [type, kind] of [["keydown", 1], ["keyup", 2]]) {
    canvas.addEventListener(type, event => {
      const code = keys.get(event.code);
      if (code === undefined) return;
      event.preventDefault();
      send(kind, code);
    }, options);
  }
  canvas.addEventListener("blur", () => send(4), options);
  canvas.addEventListener("focus", () => send(5), options);
  window.addEventListener("blur", () => send(4), options);
  canvas.addEventListener("pointermove", event =>
    send(3, Math.floor(event.offsetX), Math.floor(event.offsetY)), options);
  const resize = new ResizeObserver(() => {
    canvas.width = canvas.clientWidth;
    canvas.height = canvas.clientHeight;
    send(6, canvas.width, canvas.height);
  });
  resize.observe(canvas);
  return () => {
    lifetime.abort();
    resize.disconnect();
  };
}
