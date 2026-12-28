// Separate linear memories keep Blood's allocator independent of WASI libc.
// All byte counts follow the repr(C) layouts in packages/nav/avoidance.blood.
export async function steeringHost(wasm, memory) {
  const { instance } = await WebAssembly.instantiate(wasm);
  const kernel = instance.exports;
  kernel._initialize();
  let base = kernel.malloc(28 + 64 * 28 + 64 * 16 + 8 + 8) >>> 0;
  if (!base) throw Error("Detour scratch allocation failed");
  const neighbors = base + 28, walls = neighbors + 64 * 28;
  const settings = walls + 64 * 16, result = settings + 8;

  function avoid(subject, others, n, segments, m, options, out) {
    if (!base || (n >>> 0) > 64 || (m >>> 0) > 64) return 0;
    const source = new Uint8Array(memory().buffer);
    const target = new Uint8Array(kernel.memory.buffer);
    function copy(dest, ptr, bytes) {
      ptr >>>= 0;
      if (ptr + bytes > source.length) return false;
      target.set(source.subarray(ptr, ptr + bytes), dest);
      return true;
    }
    if (!copy(base, subject, 28) || !copy(neighbors, others, n * 28) ||
        !copy(walls, segments, m * 16) || !copy(settings, options, 8) ||
        (out >>> 0) + 8 > source.length) return 0;
    if (!kernel.bs_detour_avoid(base, neighbors, n, walls, m, settings, result)) return 0;
    // A Detour allocation may have grown the kernel memory.
    source.set(new Uint8Array(kernel.memory.buffer, result, 8), out >>> 0);
    return 1;
  }
  return {
    imports: { bs_detour_avoid: avoid },
    close() {
      if (!base) return false;
      kernel.free(base);
      base = 0;
      return true;
    },
  };
}
