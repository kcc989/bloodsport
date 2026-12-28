"""Compare action edges and held flags, never physical identifiers or wall time."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
from threading import Thread
from playwright.sync_api import sync_playwright

# First six values are edges and held state. Last two count routed key events.
# Each pair compares split A/B with explicit A/A sharing on the same raw prefix.
expected = []
def step(split, shared=None):
    expected.extend([split, shared if shared is not None else split])

step([1,0,1, 1,0,1, 0,0])
step([1,0,1, 1,0,1, 0,0])
step([1,0,1, 1,0,1, 1,0], [1,0,1, 1,0,1, 1,1])
step([1,1,0, 1,0,1, 2,0], [1,1,0, 1,0,1, 2,2])
step([1,1,0, 1,0,1, 2,0], [1,1,0, 1,0,1, 2,2])
step([2,1,1, 1,0,1, 2,0], [2,1,1, 1,0,1, 2,2])
step([2,1,1, 1,1,0, 2,0], [2,1,1, 1,1,0, 2,2])
step([2,2,0, 1,1,0, 2,0], [2,2,0, 1,1,0, 2,2])
step([3,2,1, 1,1,0, 2,0], [3,2,1, 1,1,0, 2,2])
step([3,2,1, 2,1,1, 2,1], [3,2,1, 1,1,0, 2,2])
step([3,2,1, 2,1,1, 3,1], [3,2,1, 2,1,1, 3,3])
step([3,3,0, 2,2,0, 3,1], [3,3,0, 2,2,0, 3,3])
expected.extend(expected[4:6])  # seek back across subsequent disconnects and blur
native = [list(map(int,line.split())) for line in Path("native.txt").read_text().splitlines()]
assert native == expected, native
with ThreadingHTTPServer(("127.0.0.1",0), partial(SimpleHTTPRequestHandler,directory="public")) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"))
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_function("!!window.sample")
        trace = page.evaluate("""() => {
          const pad = index => ({index,id:"Twin",connected:true,mapping:"standard",axes:[0,0],
            buttons:Array.from({length:17},()=>({pressed:false}))});
          const devices = [pad(0),null,pad(2)], output = [];
          Object.defineProperty(navigator,"getGamepads",{configurable:true,value:()=>devices});
          const press = (i,b,v=true) => devices[i].buttons[b].pressed=v;
          const join = (i,b) => {press(i,b);sample();press(i,b,false);sample()};
          join(0,9);join(0,8);join(2,8);
          press(0,0);press(2,1);output.push(...sample());
          join(2,9);output.push(...sample());
          const key = (code,down) => document.activeElement.dispatchEvent(
            new KeyboardEvent(down?"keydown":"keyup",{code,bubbles:true}));
          key("KeyA",true);devices[0]=null;output.push(...sample());
          const checkpoint=cursor();
          key("KeyA",false);output.push(...sample());
          devices[0]=pad(0);press(0,0);output.push(...sample());
          press(0,0,false);sample();join(0,9);press(0,0);output.push(...sample());
          join(2,3);output.push(...sample());
          join(0,3);output.push(...sample());
          join(2,9);press(2,0);output.push(...sample());
          key("KeyB",true);output.push(...sample());
          key("KeyA",true);output.push(...sample());
          document.activeElement.blur();output.push(...sample());
          output.push(...sample(checkpoint));
          const canvas=document.querySelector("canvas");
          canvas.focus();
          Object.defineProperty(navigator,"getGamepads",{value:undefined});
          key("KeyA",true);
          const fallback=sample();
          if(canvas.dataset.pads!=="keyboard-only" || !fallback[0][2] || fallback[0][5] ||
              !fallback[1][2] || !fallback[1][5]) throw Error("keyboard fallback");
          finish();
          return output;
        }""")
        assert trace == native, trace
        browser.close()
    server.shutdown()
print("SDL virtual / Chromium synthetic pads, independent replay snapshots",len(native))
