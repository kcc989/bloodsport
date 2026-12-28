// Register a reader inside the existing sandbox module so it sees the live token.
window.terrainRead = ([body, terrain]) => {
  const ptr = app.blood_alloc(36, 16);
  if (!ptr) throw Error("Observation allocation failed");
  try {
    const count = app.terrain_read(world, body, terrain, ptr, 9);
    if (count < 0) throw Error("Invalid collider selection");
    const values = new Float32Array(app.memory.buffer, ptr, count ? 9 : 7);
    return [count, ...values];
  } finally {
    app.blood_free(ptr, 36);
  }
};
