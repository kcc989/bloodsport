// Every client has separate Blood and solver memories. Count the actual
// imports used by the application and export trusted save bytes after timing.
export const modes = ["scalar","spatial","bulk","vectors"];
export const crossings = [201,152,52,126];

export function bridge(solver) {
  const env = {};
  let calls = 0;
  for (const [name,fn] of Object.entries(solver)) {
    if (name.startsWith("bsp_")) env[name] = (...args) => { calls++; return fn(...args); };
  }
  return {
    env, solver,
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

// One private solver instance per client. A different world must bind
// again. All temporary views are created after calls that can grow memory.
export function reader(host, app, state, travel, mode) {
  if (mode !== 2) return tick => app.crowd_read(state,50,tick,travel,50,mode);
  const solver = host.solver;
  if (solver.bsp_gather_abi?.() !== 65536) throw Error("unsupported position ABI");
  const world = app.crowd_ids(state,50,travel,50);
  if (!world) throw Error("runner IDs unavailable");
  // The app closes its world in finally, releasing the bound list too.
  const token = solver.bsp_gather_begin(world,50,3);
  if (!token) throw Error("unable to allocate position list");
  const ids = new Uint32Array(app.memory.buffer,travel,50);
  for (let i=0;i<50;i++) {
    if (!solver.bsp_gather_bind(world,token,i,ids[i])) throw Error("invalid runner ID");
  }
  return tick => {
    const ptr = host.env.bsp_gather_read(world,token,50,3) >>> 0;
    if (!ptr) throw Error("gather failed: " + solver.bsp_gather_status(world,token));
    new Uint8Array(app.memory.buffer,travel+200,600)
      .set(new Uint8Array(solver.memory.buffer,ptr,600));
    return app.crowd_read(state,50,tick,travel,200,2);
  };
}
