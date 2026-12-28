// Register a reader inside the existing sandbox module so it sees the live token.
window.terrainRead = ([body, terrain]) => {
  const capacity = 7 + 64 * 10;
  const ptr = app.blood_alloc(capacity * 4, 16);
  if (!ptr) throw Error("Observation allocation failed");
  try {
    const count = app.terrain_read(world, body, terrain, ptr, capacity);
    if (count === -2) throw Error("Contact readback exceeded its budget");
    if (count < 0) throw Error("Invalid collider selection");
    const values = new Float32Array(app.memory.buffer, ptr, 7 + 10 * count);
    return [count, ...values];
  } finally {
    app.blood_free(ptr, capacity * 4);
  }
};
