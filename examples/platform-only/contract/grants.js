import {attachClipboard,attachExports,readSelected} from "./host.js";

// Test-only providers. Do not access the system clipboard or an OS picker.
export async function grants() {
  const data=Uint8Array.of(1,2,3);
  let calls=0, writes=0, aborted=0, commits=0;
  const clip=attachClipboard(), save=attachExports();
  const button=document.createElement("button");
  button.textContent="Grant";
  document.body.append(button);
  const pending={};
  function defer() {
    return new Promise((resolve,reject)=>Object.assign(pending,{resolve,reject}));
  }
  const clipboard={readText(){ calls++; return defer() },writeText(){ writes++ }};
  Object.defineProperty(navigator,"clipboard",{configurable:true,value:clipboard});
  const writer={
    async write(){ writes++ },
    async abort(){ aborted++ },
    close(){ commits++; return defer() }
  };
  const handle={
    kind:"file", name:"fixture",
    getFile:async()=>new File([data],"fixture",{lastModified:1}),
    requestPermission:defer,
    createWritable:async()=>writer
  };
  window.showOpenFilePicker=async()=>{ calls++; return [handle] };
  window.showSaveFilePicker=async()=>{ calls++; return handle };
  const copy=e=>clip.write(e,"unchanged");
  const store=e=>save.saveAs(e,"fixture",data);
  const fake=new MouseEvent("click");
  if ((await copy(fake)).status!==-4 || await store(fake)!==-4 ||
      save.download(fake,"fixture",data)!==-4 || writes || calls) throw Error("synthetic activation");

  // The application owns drop acceptance. A drop is no write permission.
  const source=new DataTransfer();
  source.items.add(await handle.getFile());
  button.ondrop=e=>{
    e.preventDefault();
    window.dropCheck=Promise.all([readSelected(e.dataTransfer.files[0],3),store(e),copy(e)]);
  };
  button.dispatchEvent(new DragEvent("drop",{dataTransfer:source,cancelable:true}));
  const [file,denied,other]=await dropCheck;
  if (file.status!==3 || file.bytes.join()!=="1,2,3" || denied!==-4 || other.status!==-4 ||
      calls || writes) throw Error("drop grant");
  const abort=new AbortController();
  const read=readSelected(source.files[0],3,abort.signal);
  abort.abort();
  if ((await read).status!==-8) throw Error("stale read");

  const freeze=()=>document.dispatchEvent(new Event("freeze"));
  const resume=()=>document.dispatchEvent(new Event("resume"));
  const actions={
    async staleRead(e) {
      const result=clip.read(e,16);
      freeze();
      pending.resolve("discard");
      const value=await result;
      if(value.bytes) throw Error("stale text");
      return value.status;
    },
    async frozen(e) {
      const a=await copy(e), b=await store(e);
      resume();
      if(a.status!==-4 || writes || calls!==1) throw Error("frozen grant");
      return b;
    },
    async select(e) { return (await save.selectExisting(e,8)).status },
    async replace(e) {
      const result=save.replaceExisting(e,data);
      save.cancel();
      pending.resolve("denied");
      return result;
    },
    async revoked(e) {
      if(writes || commits || aborted) throw Error("unexpected effect");
      return save.replaceExisting(e,data);
    },
    async beforeClose(e) {
      writer.write=async()=>{writes++; freeze(); resume()};
      const result=await store(e);
      if(aborted!==1 || commits || writes!==1) throw Error("staging");
      return result;
    },
    async afterClose(e) {
      writer.write=async()=>{writes++};
      writer.close=async()=>{
        commits++;
        save.cancel();
        throw new DOMException("failure","NotAllowedError");
      };
      const result=await store(e);
      if(commits!==1 || writes!==2) throw Error("commit count");
      return result;
    },
    async success(e) {
      writer.close=async()=>{commits++;save.close()};
      const result=await store(e);
      clip.close();
      if(commits!==2 || writes!==3 || await store(e)!==-5) throw Error("close");
      return result;
    }
  };
  button.onclick=e=>{window.result=actions[window.action](e)};
}
