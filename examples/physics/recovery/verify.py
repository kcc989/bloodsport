"""Separate writers and readers. No saved runtime handles cross processes."""
import argparse
import base64
import ctypes as c
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parents[3] / "target/physics/recovery"
CAP = 262144
TRACE = 480
HEAD = 20


class Native:
    def __init__(self):
        self.app = c.CDLL(str(HERE/"recovery.so"))

    def call(self, op, mode, data=b""):
        buf = c.create_string_buffer(data, CAP)
        rows = (c.c_uint32*TRACE)()
        if op == "write":
            n = self.app.write_case(mode,buf,CAP,rows,TRACE)
            assert 0 < n <= CAP
            return buf.raw[:n],list(rows)
        if op == "read":
            assert self.app.read_case(mode,buf,len(data),rows,TRACE)==1
            return list(rows)
        return self.app.inspect_case(buf,len(data))


class Browser:
    def __init__(self):
        from playwright.sync_api import sync_playwright
        self.p = sync_playwright().start()
        self.browser = self.p.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        self.page = self.browser.new_page()
        self.page.evaluate("""async data=>{
            const bytes=Uint8Array.from(atob(data),x=>x.charCodeAt(0))
            const {instance}=await WebAssembly.instantiate(bytes)
            instance.exports.__wasm_call_ctors?.()
            window.app=instance.exports
            window.buf=window.app.blood_alloc(262144,16)
            window.rows=window.app.blood_alloc(480*4,16)
            if(!buf||!rows) throw Error('allocation')
        }""",base64.b64encode((HERE/"recovery.wasm").read_bytes()).decode())

    def call(self, op, mode, data=b""):
        value = self.page.evaluate("""([op,m,input])=>{
            const bytes=n=>new Uint8Array(app.memory.buffer,buf,n)
            const trace=()=>Array.from(new Uint32Array(app.memory.buffer,rows,480))
            bytes(input.length).set(input)
            if(op==='write'){
                const n=app.write_case(m,buf,262144,rows,480)
                if(n<=0||n>262144) throw Error('write')
                return [Array.from(bytes(n)),trace()]
            }
            if(op==='read'){
                if(!app.read_case(m,buf,input.length,rows,480)) throw Error('read '+m)
                return trace()
            }
            return app.inspect_case(buf,input.length)
        }""",[op,mode,list(data)])
        return (bytes(value[0]),value[1]) if op=="write" else value

    def close(self):
        self.browser.close()
        self.p.stop()


def checksum(data):
    h = 0xcbf29ce484222325
    for v in data:
        h = (h^v)*0x100000001b3 & 0xffffffffffffffff
    return h


def check_errors(call, data):
    def check(blob, code):
        assert call("inspect",0,blob)==code*17
    check(data[:8],1)
    check(b"Z"+data[1:],2)
    check(data[:4]+bytes([data[4]^0x80])+data[5:],3)
    check(data[:-1],4)
    check(data[:-1]+bytes([data[-1]^1]),5)
    # A payload cut short, in an envelope that is right for it.
    cut = data[HEAD:-4]
    assert call("inspect",0,data[:8]+struct.pack("<IQ",len(cut),checksum(cut))+cut)==6


def run(args):
    host,action,path=args.worker
    folder=Path(path)
    app=(Browser if host=="web" else Native)()
    try:
        for mode in (2,3,4,5,0):
            file=folder/f"{host}-{mode}"
            ref=file.with_suffix(".trace")
            if action=="write":
                data,rows=app.call("write",mode)
                file.write_bytes(data)
                if mode:
                    ref.write_bytes(struct.pack("<480I",*rows))
                continue
            data=file.read_bytes()
            rows=app.call("read",mode,data)
            if mode:
                assert struct.pack("<480I",*rows)==ref.read_bytes()
                assert app.call("inspect",mode,data)==0
                check_errors(app.call,data)
                if args.web:
                    other="web" if host=="native" else "native"
                    assert app.call("read",mode,(folder/f"{other}-{mode}").read_bytes())==rows
            else:
                assert app.call("inspect",mode,data)==2*17
                assert app.call("read",mode,data)==rows
                ref.write_bytes(struct.pack("<480I",*rows))
                if args.web:
                    other="web" if host=="native" else "native"
                    assert app.call("read",mode,(folder/f"{other}-{mode}").read_bytes())==rows
            print(host,mode,len(data),"bytes, first contact events / idle asleep",rows[2:4])
    finally:
        if host=="web":
            app.close()


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--web",action="store_true")
    cli.add_argument("--worker",nargs=3)
    args=cli.parse_args()
    if args.worker:
        run(args)
    else:
        with tempfile.TemporaryDirectory() as path:
            for phase in ("write","read"):
                for host in (["native","web"] if args.web else ["native"]):
                    subprocess.run([sys.executable,__file__,*sys.argv[1:],"--worker",host,phase,path],check=True)
            if args.web:
                folder=Path(path)
                for mode in (2,3,4,5,0):
                    assert (folder/f"native-{mode}").read_bytes()==(folder/f"web-{mode}").read_bytes()
            print("Fresh-process restore and diagnostic checks passed")
