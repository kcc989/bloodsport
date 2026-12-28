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
import zlib

TARGET = Path(__file__).resolve().parents[3] / "backends/physics-rapier/target"
HERE = TARGET / "recovery"
CAP = 65536
TRACE = 480
MAGIC = b"BSPORT\0rapier3d/0.22.0+enhanced-determinism\0"


class Native:
    def __init__(self, previous):
        self.app = c.CDLL(str(HERE/"recovery.so"))
        if previous:
            self.old = c.CDLL(str(TARGET/"previous/release/libbloodsport_rapier.so"))
            self.old.bsp_component.restype = c.c_float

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
        if op == "inspect":
            return self.app.inspect_case(buf,len(data))
        old = self.old
        assert old.bsp_begin_bytes(len(data))
        for i in range(0,len(data),4):
            old.bsp_write_word(i,c.c_uint32(int.from_bytes(data[i:i+4],"little")))
        w = old.bsp_decode()
        if not w:
            return []
        n = old.bsp_encode(w)
        assert 0 < n <= CAP
        saved = b"".join(struct.pack("<I",old.bsp_read_word(i)&0xffffffff) for i in range(0,n,4))[:n]
        assert self.call("read",mode,saved)==self.call("read",mode,data)
        b = old.bsp_at(w,1,0)
        result = []
        for _ in range(120):
            assert old.bsp_step(w,c.c_float(1/120),1)
            result.append(struct.unpack("<I",struct.pack("<f",old.bsp_component(w,b,1)))[0])
        assert old.bsp_close(w)
        return result


class Browser:
    def __init__(self, previous):
        from playwright.sync_api import sync_playwright
        self.p = sync_playwright().start()
        self.browser = self.p.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        self.page = self.browser.new_page()
        paths = [HERE/"solver.wasm",HERE/"recovery.wasm"]
        if previous:
            paths.append(TARGET/"previous/wasm32-unknown-unknown/release/bloodsport_rapier.wasm")
        self.page.evaluate("""async ([solver,app,old])=>{
            async function load(data,env={}) {
                const bytes=Uint8Array.from(atob(data),x=>x.charCodeAt(0))
                const {instance}=await WebAssembly.instantiate(bytes,{env})
                instance.exports.__wasm_call_ctors?.()
                return instance.exports
            }
            window.app=await load(app,await load(solver))
            if(old) window.old=await load(old)
            window.buf=window.app.blood_alloc(65536,16)
            window.rows=window.app.blood_alloc(480*4,16)
            if(!buf||!rows) throw Error('allocation')
        }""",[base64.b64encode(path.read_bytes()).decode() for path in paths])

    def call(self, op, mode, data=b""):
        value = self.page.evaluate("""([op,m,input])=>{
            const bytes=n=>new Uint8Array(app.memory.buffer,buf,n)
            const trace=()=>Array.from(new Uint32Array(app.memory.buffer,rows,480))
            bytes(input.length).set(input)
            if(op==='write'){
                const n=app.write_case(m,buf,65536,rows,480)
                if(n<=0||n>65536) throw Error('write')
                return [Array.from(bytes(n)),trace()]
            }
            if(op==='read'){
                if(!app.read_case(m,buf,input.length,rows,480)) throw Error('read '+m)
                return trace()
            }
            if(op==='inspect') return app.inspect_case(buf,input.length)
            if(!old.bsp_begin_bytes(input.length)) throw Error('stage')
            for(let i=0;i<input.length;i+=4)
                old.bsp_write_word(i,input[i]|input[i+1]<<8|input[i+2]<<16|input[i+3]<<24)
            const w=old.bsp_decode()
            if(!w) return []
            const size=old.bsp_encode(w)
            if(size<=0 || size>65536) throw Error('previous encode')
            const saved=new DataView(app.memory.buffer,buf,65536)
            for(let i=0;i<size;i+=4) saved.setUint32(i,old.bsp_read_word(i),true)
            if(!app.read_case(m,buf,size,rows,480)) throw Error('old writer')
            const oldRows=trace()
            bytes(input.length).set(input)
            if(!app.read_case(m,buf,input.length,rows,480)||trace().some((v,i)=>v!==oldRows[i]))
                throw Error('old writer replay')
            const b=old.bsp_at(w,1,0), heights=[]
            for(let i=0;i<120;i++){
                if(!old.bsp_step(w,1/120,1)) throw Error('step')
                heights.push(new Uint32Array(new Float32Array([old.bsp_component(w,b,1)]).buffer)[0])
            }
            if(!old.bsp_close(w)) throw Error('close')
            return heights
        }""",[op,mode,list(data)])
        return (bytes(value[0]),value[1]) if op=="write" else value

    def close(self):
        self.browser.close()
        self.p.stop()


def check_errors(call, data):
    def check(blob, code):
        assert call("inspect",0,blob)==code*17
    check(data[:8],1)
    check(b"Z"+data[1:],2)
    check(data[:7]+b"x"+data[8:],3)
    check(data[:-1],4)
    check(data[:-1]+bytes([data[-1]^1]),5)
    def patch(offset,value):
        blob=bytearray(data)
        struct.pack_into("<I",blob,len(MAGIC)+offset,value)
        struct.pack_into("<I",blob,len(blob)-4,zlib.crc32(blob[:-4]))
        return bytes(blob)
    check(patch(0,0x0016ffff),6)
    check(patch(4,1234),7)
    # Invalid refresh flag on schema 5, zero solver iterations on schemas 2–4.
    value = 2 if struct.unpack_from("<I",data,len(MAGIC))[0]==0x00160005 else 0
    assert call("inspect",0,patch(12,value))==8


def run(args):
    host,action,path=args.worker
    folder=Path(path)
    app=(Browser if host=="web" else Native)(args.previous and action=="read")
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
                if args.previous:
                    assert app.call("old",mode,data)==(rows[::4] if mode<4 else [])
                if args.web:
                    other="web" if host=="native" else "native"
                    assert app.call("inspect",mode,(folder/f"{other}-{mode}").read_bytes())==7*17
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
    cli.add_argument("--previous",action="store_true")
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
                assert (folder/"native-0").read_bytes()==(folder/"web-0").read_bytes()
            print("Fresh-process restore and diagnostic checks passed", "including previous reader" if args.previous else "")
