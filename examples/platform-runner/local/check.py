"""Compare action edges and held flags, never physical identifiers or wall time."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
from threading import Thread
from playwright.sync_api import sync_playwright

expected = [
    [1,0,1, 1,0,1],
    [1,0,1, 1,0,1],
    [1,1,0, 1,0,1],
    [1,1,0, 1,0,1],
    [2,1,1, 1,0,1],
    [2,2,0, 1,1,0],
]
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
          Object.defineProperty(navigator,"getGamepads",{value:()=>devices});
          const press = (i,b,v=true) => devices[i].buttons[b].pressed=v;
          const join = (i,b) => {press(i,b);sample();press(i,b,false);sample()};
          join(0,9);join(0,8);join(2,8);
          press(0,0);press(2,1);output.push(sample());
          join(2,9);output.push(sample());
          devices[0]=null;output.push(sample());
          devices[0]=pad(0);press(0,0);output.push(sample());
          press(0,0,false);sample();join(0,9);press(0,0);output.push(sample());
          document.activeElement.blur();output.push(sample());
          finish();
          return output;
        }""")
        assert trace == native, trace
        browser.close()
    server.shutdown()
print("SDL virtual / Chromium synthetic pads, independent replay",native)
