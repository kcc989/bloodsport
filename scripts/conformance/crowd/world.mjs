// The two ways to read the bodies, in the order of the mode numbers of crowd_read.
export const modes = ["scalar","bulk"];

// Copy the save of the world out of the application memory. Call this outside a timed interval.
export function save(app, state, n=50) {
  const length = app.crowd_save(state,n,0,0) >>> 0;
  if (!length || length > 16777216) throw Error("world save failed");
  const ptr = app.blood_alloc(length,16) >>> 0;
  if (!ptr) throw Error("out of memory");
  try {
    if (app.crowd_save(state,n,ptr,length) !== length) throw Error("world save changed");
    return new Uint8Array(app.memory.buffer,ptr,length).slice();
  } finally { app.blood_free(ptr,length); }
}
