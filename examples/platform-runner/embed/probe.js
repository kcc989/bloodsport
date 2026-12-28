import {attach} from "./host.js";

function check(ok,label){if(!ok) throw Error(label)}
const tick=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
const key=(c,code)=>c.dispatchEvent(new KeyboardEvent("keydown",{code}));
const waitFor=async test=>{
  for(let i=0;i<120;i++){ if(test()) return; await tick(); }
  throw Error("Context handoff timeout");
};

export async function probe({api,canvases:[a,b],mount}){
  const originalAdd=EventTarget.prototype.addEventListener, Observer=window.ResizeObserver;
  let active=0,added=0,observers=0,allocations=0,frees=0,peak=0;
  const live=new Map();
  const startBytes=api.memory.buffer.byteLength;
  // Count signal-scoped registrations, including the app's context listeners.
  EventTarget.prototype.addEventListener=function(type,cb,opts){
    const result=originalAdd.call(this,type,cb,opts);
    if(opts?.signal && [window,document,a,b].includes(this)){
      ++added; ++active;
      originalAdd.call(opts.signal,"abort",()=>--active,{once:true});
    }
    return result;
  };
  window.ResizeObserver=class extends Observer {
    observe(el){ super.observe(el); ++observers; }
    disconnect(){ super.disconnect(); --observers; }
  };
  const tracked={...api,
    blood_alloc(n,align){
      const p=api.blood_alloc(n,align)>>>0;
      check(p && !live.has(p),"invalid allocation");
      live.set(p,n);++allocations;
      peak=Math.max(peak,[...live.values()].reduce((x,y)=>x+y,0));
      return p;
    },
    blood_free(p,n){
      check(live.get(p)===n,"invalid free");
      live.delete(p); ++frees;
      api.blood_free(p,n);
    }
  };
  try {
    a.focus();
    const saved=[a.outerHTML,b.outerHTML];
    let failed=false;
    try {attach(a,()=>{throw Error("intentional")},{width:20,height:30})}
    catch(error){failed=error.message==="intentional"}
    check(failed && !active && !observers && a.style.width==="" && a.width===320,"failed mount");
    check(a.outerHTML===saved[0],"failed mount changed DOM");
    const left=mount(tracked,a,"K4"),right=mount(tracked,b,"J3");
    const perView=active/2;
    check(perView>0 && observers===2,"registration");
    let duplicate=false;
    try {mount(tracked,a,"K4")} catch(error){duplicate=error.message==="Canvas already attached"}
    check(duplicate && live.size===2 && active===perView*2,"duplicate");
    key(a,"KeyK");
    check(left.state().held && !right.state().held && left.frame()(),"left key");
    const gl=a.getContext("webgl"), extension=gl.getExtension("WEBGL_lose_context");
    check(extension,"WEBGL_lose_context required");
    const pixel=new Uint8Array(4);
    gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
    check(pixel[0]===255 && pixel[1]===255,"draw");
    const stale=left.frame();
    extension.loseContext();
    await waitFor(()=>left.state().lost);
    b.focus();key(b,"KeyJ");
    check(!stale() && !left.state().held && right.state().held && right.frame()(),"peer during loss");
    extension.restoreContext();
    await waitFor(()=>!left.state().lost);
    check(!stale() && left.frame()() && left.state().generation===2,"replacement context");
    left.close();
    left.close();
    check(left.signal.aborted && active===perView && observers===1,"first release");
    for(let i=0;i<100;i++){
      const view=mount(tracked,a,"K4");
      const old=view.frame();
      a.focus();key(a,"KeyK");
      check(view.state().presses===1 && active===2*perView,"event count");
      view.close();
      key(a,"KeyK");
      check(!old() && view.state().presses===1 && active===perView && observers===1,"stale callbacks");
    }
    await tick();
    check(right.frame()() && right.state().presses===1,"sibling");
    right.close();
    check(a.outerHTML===saved[0] && b.outerHTML===saved[1],"renderer-owned size");
    // A configured host also honors newer external values on detach.
    a.style.setProperty("height","110px","important");
    const configured=attach(a,()=>{},{width:200,height:90});
    await tick();
    check(a.width===200 && a.height===90,"configured size");
    a.style.width="222px";a.width=777;
    await tick();
    configured();
    check(a.width===777 && a.style.width==="222px" && a.height===180 &&
      a.style.height==="110px" && a.style.getPropertyPriority("height")==="important","external update");
    check(!active && !observers && !live.size && allocations===frees,"cleanup");
    return {added,active,observers,allocations,frees,peak,startBytes,endBytes:api.memory.buffer.byteLength};
  } finally {
    EventTarget.prototype.addEventListener=originalAdd;
    window.ResizeObserver=Observer;
  }
}
