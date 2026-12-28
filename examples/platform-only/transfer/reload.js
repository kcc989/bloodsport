// Isolated origin-private fixture. Only the test creates or writes files.
// Applications call readCurrent with a handle they already own.
import {readCurrent} from "./host.js";

export async function probe() {
  const {instance:{exports:w}} = await WebAssembly.instantiateStreaming(fetch("./tuning.wasm"));
  const state = w.blood_alloc(w.bs_tuning_size(), 16);
  const live = w.blood_alloc(8, 16);
  const scratch = w.blood_alloc(8, 16);
  const view = (p,n) => new Uint8Array(w.memory.buffer, p, n);
  view(state,w.bs_tuning_size()).fill(0);
  view(live,8).fill(0);
  const begin = () => w.bs_tuning_begin(state,1);
  function finish(ticket, result) {
    if (result.bytes) view(scratch,8).set(result.bytes);
    const code = w.bs_tuning_finish(state,1,ticket,BigInt(result.status),scratch,8,live,8);
    return [code, Number(w.bs_tuning_generation(state,1)), view(live,8)[0]];
  }
  const dir = await navigator.storage.getDirectory();
  const key = "test-" + crypto.randomUUID();
  let handle = await dir.getFileHandle(key,{create:true});
  async function write(text) {
    const stream = await handle.createWritable();
    await stream.write(text);
    await stream.close();
  }
  const rows = [];
  try {
    for (const text of ["1\n","1\n","2\n","?","too large",null,"2\n","1\n"]) {
      if (text === null) await dir.removeEntry(key);
      else {
        handle = await dir.getFileHandle(key,{create:true});
        await write(text);
      }
      rows.push(finish(begin(),await readCurrent(handle,8)));
    }
    const stale = begin();
    const old = await readCurrent(handle,8);
    await write("3\n");
    rows.push(finish(begin(),await readCurrent(handle,8)));
    rows.push(finish(stale,old));
    const controller = new AbortController();
    const ticket = begin();
    const pending = readCurrent(handle,8,controller.signal);
    controller.abort();
    rows.push(finish(ticket,await pending));
    rows.push(finish(begin(),await readCurrent(await handle.getFile(),8)));
    const denied = {kind:"file", getFile() { throw new DOMException("", "NotAllowedError"); }};
    rows.push(finish(begin(),await readCurrent(denied,8)));
    return rows;
  } finally {
    await dir.removeEntry(key);
    w.blood_free(state,w.bs_tuning_size());
    w.blood_free(live,8);
    w.blood_free(scratch,8);
  }
}
