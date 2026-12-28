// Caller-owned, latest request wins. No queue of pending transfers.
export function decodeQueue(module) {
  let active, closed = false;
  function load(files, onPhase = () => {}) {
    if (closed) throw Error("queue closed");
    if (files.length !== 5) throw Error("expected five records");
    active?.cancel();
    const worker = new Worker(new URL("./worker.js",import.meta.url),{type:"module"});
    const {promise,resolve,reject} = Promise.withResolvers();
    const finish = (publish,value) => {
      if (active !== job) return;
      active = undefined;
      worker.terminate();
      publish(value);
    };
    const job = {
      result:promise,
      cancel:() => finish(reject,new DOMException("cancelled","AbortError")),
    };
    active = job;
    worker.onmessage = ({data}) => {
      if (active !== job) return;
      if (data.phase) {
        try { onPhase(data.phase); } catch (error) { finish(reject,error); }
      } else if (data.error) finish(reject,Error(data.error));
      else finish(resolve,data.output);
    };
    worker.onerror = event => finish(reject,Error(event.message));
    worker.onmessageerror = () => finish(reject,Error("invalid worker response"));
    try { worker.postMessage({module,files:Array.from(files)}); }
    catch (error) { finish(reject,error); }
    return job;
  }
  return {load,close() { closed = true; active?.cancel(); }};
}
