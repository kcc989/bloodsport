// Consume decoder output on the producer thread. The caller controls when to
// request another chunk, queue it, wait for space or stop. See the matching
// Blood exports in examples/audio/import.blood.
export async function* decodeStereo16(api, chunks) {
  const bytes = 8 + 2048 + 4096;
  const state = api.blood_alloc(bytes, 16) >>> 0;
  if (!state) throw new Error("PCM allocation");
  const input = state + 8, output = input + 2048;
  try {
    new Uint8Array(api.memory.buffer, state, 8).fill(0);
    for await (const chunk of chunks) {
      if (!(chunk instanceof Uint8Array)) throw new TypeError("Expected PCM16 bytes");
      // Even with three carried bytes this produces no more than 512 frames.
      for (let i = 0; i < chunk.length; i += 2048) {
        const part = chunk.subarray(i, i+2048);
        new Uint8Array(api.memory.buffer, input, part.length).set(part);
        const n = api.bs_pcm_chunk(state, input, part.length, output, 1024);
        if (n < 0 || n > 512) throw new Error("PCM decode");
        if (n) yield new Float32Array(api.memory.buffer, output, n*2).slice();
      }
    }
    if (!api.bs_pcm_aligned(state)) throw new RangeError("Partial stereo frame");
  } finally {
    api.blood_free(state, bytes);
  }
}
