import { readFileSync, writeFileSync } from 'node:fs';
import { strict as assert } from 'node:assert';
const [dir, path, action] = process.argv.slice(2);
async function load(name, imports = {}) {
  const { instance } = await WebAssembly.instantiate(readFileSync(dir + '/' + name + '.wasm'), imports);
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}
const app = await load('drop', {env: await load('solver')});
const capacity = 1024 * 1024, count = 1200;
const buffer = app.blood_alloc(capacity, 16);
const trace = app.blood_alloc(count * 4, 16);
assert(buffer && trace);
const memory = (ptr, n) => new Uint8Array(app.memory.buffer, ptr, n);
const result = () => Buffer.from(memory(trace, count * 4));
if (action === 'write') {
  const n = app.snapshot_write(buffer, capacity, trace, count);
  assert(n > 0 && n <= capacity);
  writeFileSync(path, memory(buffer, n));
  writeFileSync(path + '.trace', result());
} else {
  const data = readFileSync(path);
  const n = data.length;
  memory(buffer, n).set(data);
  if (action === "reject") {
    assert.equal(app.snapshot_read(buffer, n, trace, count), 0);
  } else {
    assert.equal(app.snapshot_read(buffer, n, trace, count), 1);
    assert.deepEqual(result(), readFileSync(path + '.trace'));
    for (const i of [0, 45, Math.floor(n / 2), n - 1]) {
      memory(buffer, n)[i] ^= 1;
      assert.equal(app.snapshot_read(buffer, n, trace, count), 0);
      memory(buffer, n)[i] ^= 1;
    }
    for (const length of [0, n - 1, n + 1]) assert.equal(app.snapshot_read(buffer, length, trace, count), 0);
  }
}
app.blood_free(trace, count * 4);
app.blood_free(buffer, capacity);
