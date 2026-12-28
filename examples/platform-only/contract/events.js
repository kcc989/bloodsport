import {attach,attachText,Kind} from "./host.js";

function check(ok,message) { if(!ok) throw Error(message); }

export function setup() {
  const canvas=document.querySelector("canvas");
  const events=[],text=[];
  const host=attach(canvas,e=>events.push(e),null,{positions:true,keyCodes:["KeyQ"]});
  canvas.focus();
  for (const type of ["keydown","keyup"])
    canvas.dispatchEvent(new KeyboardEvent(type,{code:"KeyQ",key:"a"}));
  const keys=events.filter(e=>e.kind===Kind.Down || e.kind===Kind.Up);
  check(keys.length===2 && keys.every(e=>e.a===20),"logical label changed scancode");

  const field=document.createElement("input");
  document.body.append(field);
  const stop=attachText(field,e=>text.push([e.kind,e.text]));
  field.focus();
  const insert=data=>field.dispatchEvent(new InputEvent("input",{inputType:"insertText",data}));
  const composition=(type,data)=>field.dispatchEvent(new CompositionEvent(type,{data}));
  composition("compositionstart","");
  composition("compositionupdate","に");
  document.dispatchEvent(new Event("freeze"));
  insert("stale");
  check(stop.selection()===null,"frozen field exposed selection");
  document.dispatchEvent(new Event("resume"));
  composition("compositionend","stale");
  check(JSON.stringify(text)===JSON.stringify([["preedit","に"],["preedit",""]]),"late composition");
  return {
    events,
    finishText(){
      check(text.length===3 && text[2][0]==="commit" && text[2][1]==="aé","UTF-8 commit");
      field.type="password";
      insert("ignored");
      check(text.length===3 && stop.selection()===null,"field changed");
      stop();
      field.remove();
      canvas.focus();
    },
    finish(){
      const buttons=()=>events.filter(e=>e.kind===9 || e.kind===10);
      const actual=buttons();
      check(actual.length===4 && actual.every((e,i)=>e.kind===(i<2?9:10) &&
        e.a===(i%2?3:1) && e.position.x===32 && e.position.y===24),"button chord");
      const pointer=type=>canvas.dispatchEvent(new PointerEvent(type,{
        pointerId:99,pointerType:"mouse",button:0,buttons:type==="pointerdown"?1:0}));
      pointer("pointerdown");
      pointer("pointercancel");
      pointer("lostpointercapture");
      check(buttons().length===6 && buttons()[5].kind===10,"cancel release");
      const wheel=ctrlKey=>canvas.dispatchEvent(new WheelEvent("wheel",
        {deltaMode:1,deltaX:.5,deltaY:-1.25,ctrlKey}));
      wheel(true);
      wheel(false);
      const lines=events.filter(e=>e.kind===Kind.WheelLine);
      check(lines.length===1 && lines[0].a===128 && lines[0].b===-320,"wheel units");

      const pad={mapping:"standard",index:2,id:"virtual",connected:true,axes:[-1],
        buttons:Array.from({length:5},(_,i)=>({pressed:i===4}))};
      const override=value=>Object.defineProperty(navigator,"getGamepads",{value,configurable:true});
      override(()=>[null,null,pad]);
      try {
        const ids=Uint32Array.of(999);
        check(host.pollPads() && host.controllers(ids)===1 && ids[0]===2,"controller");
        override(()=>{throw new DOMException("","NotAllowedError")});
        check(!host.pollPads() && host.controllers(ids)===-3,"revoked");
        const trace=events.filter(e=>e.device===2).map(e=>[e.kind,e.a,e.b]);
        check(JSON.stringify(trace)==="[[17,0,0],[14,0,-32767],[15,4,0],[18,0,0]]","pad edges");
      } finally {
        delete navigator.getGamepads;
        host();
      }
    }
  };
}
