export interface Stereo16Bridge {
  memory: WebAssembly.Memory;
  blood_alloc(bytes: number, alignment: number): number;
  blood_free(ptr: number, bytes: number): void;
  bs_pcm_chunk(state: number, src: number, bytes: number, out: number, samples: number): number;
  bs_pcm_aligned(state: number): number;
}
export function decodeStereo16(api: Stereo16Bridge,
  chunks: AsyncIterable<Uint8Array> | Iterable<Uint8Array>): AsyncGenerator<Float32Array, void>;
