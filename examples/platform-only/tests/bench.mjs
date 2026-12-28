// JS-to-WASM calls only. One warm-up batch, 30 timed batches of 100k events.
const url = new URL(`http://127.0.0.1:${process.env.PORT || 8080}/button.wasm`);
const { instance } = await WebAssembly.instantiateStreaming(fetch(url));
const times = [];
let sum = 0;
for (let j = 0; j < 31; j++) {
  const start = performance.now();
  for (let i = 0; i < 100000; i++) {
    sum += instance.exports.bs_web_button(44, i & 1, 1 + (i & 1), 44, 0n);
  }
  if (j) times.push((performance.now() - start) * 10);
}
if (sum !== 10850000) throw new Error("Bad transition checksum");
times.sort((a, b) => a - b);
console.log({ node: process.version, p50_ns: times[14], p95_ns: times[28] });
