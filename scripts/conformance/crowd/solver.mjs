// Every client has separate Blood and solver memories. Count the actual
// imports used by the application and export trusted save bytes after timing.
export function bridge(solver) {
  const env = {};
  let calls = 0;
  for (const [name,fn] of Object.entries(solver)) {
    if (name.startsWith("bsp_")) env[name] = (...args) => { calls++; return fn(...args); };
  }
  return {
    env,
    reset() { calls = 0; },
    get calls() { return calls; },
    save(app, state) {
      const length = app.crowd_encode(state,50);
      if (length <= 0 || length > 16777216) throw Error("solver save failed");
      const data = new DataView(new ArrayBuffer(Math.ceil(length/4)*4));
      for (let i=0; i<length; i+=4) data.setUint32(i,solver.bsp_read_word(i),true);
      return new Uint8Array(data.buffer,0,length);
    },
  };
}
