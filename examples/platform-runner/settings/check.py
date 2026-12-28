"""Run only in run.sh's disposable staging directory."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import resource
import signal
import struct
import subprocess as sp
from threading import Thread
from zlib import crc32
from playwright.sync_api import sync_playwright

cli="./settings-cli"
file=Path.cwd()/"keys.bsc"

def capped():
    signal.signal(signal.SIGXFSZ,signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE,(100,100))

def invoke(*args,data=b"",fail=False,limit=False):
    result=sp.run([cli,*args],input=data,capture_output=True,preexec_fn=capped if limit else None)
    assert (result.returncode!=0)==fail,(args,result)
    return result.stdout

def restore(data):
    return invoke("restore",data=data).decode().strip()

invoke("new",file,"A",fail=True,limit=True)
assert not file.exists()
invoke("new",file,"A")
initial=file.read_bytes()
assert restore(initial)=="Ready generation 1 key A"
legacy=struct.pack("<4sIIIii",b"BSIP",65536,1,0,4,0)
dest=Path.cwd()/"converted.bsc"
for bad in [legacy[:-1],legacy+b"x",legacy[:20]+struct.pack("<i",5)]:
    invoke("migrate",dest,data=bad,fail=True)
    assert not dest.exists()
invoke("migrate",dest,data=legacy)
assert dest.read_bytes()==initial
invoke("migrate",dest,data=legacy,fail=True)
invoke("new",file,"B",fail=True)
invoke("update",file,"X",limit=True,fail=True)
assert file.read_bytes()==initial and not list(Path.cwd().glob(".bs-stage-*"))
with file.open("rb") as reader:
    invoke("update",file,"K")
    assert reader.read()==initial
second=file.read_bytes()
assert restore(second)=="Ready generation 2 key K"
profile=invoke("profile",data=second)
assert profile==struct.pack("<4sIIIIII",b"BSIP",131073,1,0,1,0,14)+bytes(40)
for cut in [92,93,120,183]:
    assert restore(second[:cut])=="Recovered generation 1 key A"
invalid=bytearray(second)
invalid[20]^=1
assert restore(invalid)=="Recovered generation 2 key K"
invalid[120]^=1
for bad in [invalid,b"",second[:91],second+b"x"]:
    file.write_bytes(bad)
    invoke("update",file,"Y",fail=True)
    assert file.read_bytes()==bad
# A valid CRC alone cannot authorize a binding belonging to another action.
foreign=bytearray(second)
struct.pack_into("<I",foreign,120,99)
struct.pack_into("<I",foreign,180,crc32(foreign[92:180]))
assert restore(foreign)=="Recovered generation 1 key A"
file.write_bytes(second[:100])
invoke("update",file,"Z")
assert restore(file.read_bytes())=="Ready generation 2 key Z"
print("Linux create, short write, recovery, schema validation and replacement passed")

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="public")) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"))
    page=browser.new_page()
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.set_default_timeout(5000)
    def expect(text):
        page.get_by_text(text,exact=True).wait_for()
    def load(data):
        page.set_input_files("#load",dict(name="keys.bsc",mimeType="application/octet-stream",buffer=bytes(data)))
        page.wait_for_function("!document.querySelector('fieldset').disabled")
    load(initial)
    expect("Ready generation 1 key A")
    page.select_option("select","14")
    page.keyboard.press("k")
    expect("1 hits")
    with page.expect_download() as download:
        page.click("#download")
    download.value.save_as("web.bsc")
    assert Path("web.bsc").read_bytes()==second
    expect("Ready generation 1 key A")
    load(second)
    expect("Ready generation 2 key K")
    load(invalid)
    expect("Invalid or incomplete copy. Binding unchanged.")
    assert page.input_value("select")=="14"
    load(second[:104])
    expect("Recovered generation 1 key A")
    page.select_option("select","14")
    page.evaluate("""async()=>{
        window.handle=await (await navigator.storage.getDirectory()).getFileHandle('test',{create:true});
        const w=await handle.createWritable();await w.write("untouched");await w.close();
        window.showSaveFilePicker=async()=>{throw new DOMException("no","NotAllowedError")};
        document.querySelector('#save').disabled=false;
    }""")
    page.click("#save")
    expect("Permission denied.")
    page.evaluate("()=>{window.showSaveFilePicker=async()=>{throw new DOMException('cancel','AbortError')}}")
    page.click("#save")
    expect("Cancelled.")
    page.evaluate("""()=>{window.showSaveFilePicker=async()=>({createWritable:async()=>{
        const w=await handle.createWritable();
        return {write:async blob=>{await w.write(blob.slice(0,100));throw Error("short")},
                abort:()=>w.abort(),close:()=>w.close()};
    }})}""")
    page.click("#save")
    expect("Save failed.")
    assert page.evaluate("async()=>await (await handle.getFile()).text()")=="untouched"
    expect("Recovered generation 1 key A")
    page.evaluate("()=>{window.showSaveFilePicker=async()=>handle}")
    page.click("#save")
    expect("Saved.")
    expect("Ready generation 2 key K")
    assert bytes(page.evaluate("async()=>Array.from(new Uint8Array(await (await handle.getFile()).arrayBuffer()))"))==second
    page.add_init_script("Object.defineProperty(window,'showSaveFilePicker',{value:undefined})")
    page.reload()
    expect("Save picker unavailable.")
    assert page.is_disabled("#save") and page.is_enabled("#download") and not errors,errors
    browser.close()
    server.shutdown()
print("Chromium remap, byte parity, chooser denial, staged failure, cancellation and restore passed")
