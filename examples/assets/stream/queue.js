// One caller-owned slot. Reuse only successful workers. Superseding a busy
// slot terminates it so the replacement never waits on synchronous WASM.
export function decodeQueue(module,{retainBytes=8388608,maxJobs=32}={}) {
  if (!Number.isSafeInteger(retainBytes) || retainBytes < 0 ||
      !Number.isSafeInteger(maxJobs) || maxJobs < 1) throw RangeError("invalid retention limit");
  let active, idle, closed = false, serial = 0;
  function load(files, onPhase = () => {}) {
    if (closed) throw Error("queue closed");
    if (files.length !== 5) throw Error("expected five records");
    active?.cancel();
    const reused = !!idle;
    const worker = idle ?? new Worker(new URL("./worker.js",import.meta.url),{type:"module"});
    idle = undefined;
    const id = ++serial;
    const {promise,resolve,reject} = Promise.withResolvers();
    const finish = (publish,value,keep=false) => {
      if (active !== job) return;
      active = undefined;
      worker.onmessage = worker.onerror = worker.onmessageerror = null;
      if (keep) idle = worker;
      else worker.terminate();
      publish(value);
    };
    const job = {
      result:promise,
      cancel:() => finish(reject,new DOMException("cancelled","AbortError")),
    };
    active = job;
    worker.onmessage = ({data}) => {
      if (active !== job || data.id !== id) return;
      if (data.phase) {
        try { onPhase(data.phase); } catch (error) { finish(reject,error); }
      } else if (data.error) finish(reject,Error(data.error));
      else finish(resolve,data.output,data.output.wasmBytes <= retainBytes && data.output.run < maxJobs);
    };
    worker.onerror = event => finish(reject,Error(event.message));
    worker.onmessageerror = () => finish(reject,Error("invalid worker response"));
    try { worker.postMessage({id,module:reused ? undefined : module,files:Array.from(files)}); }
    catch (error) { finish(reject,error); }
    return job;
  }
  return {load,close() {
    closed = true;
    active?.cancel();
    idle?.terminate();
    idle = undefined;
  }};
}
