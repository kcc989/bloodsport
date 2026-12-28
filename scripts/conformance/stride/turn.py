"""Measure and render public solver queries and skinned output in an installed lab."""
from array import array
import base64
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
from threading import Thread
from time import perf_counter_ns

from PIL import Image, ImageChops, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
CASES = {"Edge":24, "Reversal":54, "Turn":126, "Jump":164, "Overreach":232}


def native():
    lib = c.CDLL(str(ROOT/"libtrace.so"))
    assert lib.stride_abi() == 65536
    ptr = c.POINTER(c.c_float)
    lib.stride_orbit.argtypes = [ptr, c.c_size_t]
    lib.stride_turn.argtypes = [ptr, c.c_size_t, ptr, c.c_size_t, c.c_uint32, ptr, c.c_size_t]
    rows, pose, mesh = [(c.c_float*(n+1))() for n in (2880, 9600, 115200)]
    rows[-1] = pose[-1] = mesh[-1] = -42
    assert not lib.stride_orbit(rows, 2879)
    assert not lib.stride_turn(rows, 2880, pose, 9600, 1, mesh, 115199)
    assert not lib.stride_turn(rows, 2880, pose, 9600, 4, mesh, 115200)
    times = []
    for _ in range(13):
        start = perf_counter_ns()
        assert lib.stride_orbit(rows, 2880) == 240
        poses, meshes = [], []
        for mode in range(4):
            assert lib.stride_turn(rows, 2880, pose, 9600, mode, mesh, 115200) == 240
            assert rows[-1] == pose[-1] == mesh[-1] == -42
            poses.append(bytes(pose)[:-4])
            meshes.append(bytes(mesh)[:-4])
        times.append((perf_counter_ns()-start)/240000)
        packet = [bytes(rows)[:-4], *poses, *meshes]
        if len(times) == 1:
            reference = packet
        assert packet == reference
    return [array("f", b) for b in packet], sorted(times[1:])[6]


def local(rows, t, x, z):
    y,w = rows[1440+6*t:1442+6*t]
    co,si = 1-2*y*y,2*y*w
    return co*x-si*z, si*x+co*z


def measure(data):
    rows, fk, ik, fixed, locked, _, free_mesh, _, mesh = data
    assert ik == locked
    assert all(math.isfinite(v) for buf in data for v in buf)
    single, misses = [], []
    for t in range(240):
        k = 1440+t*6
        a,b = rows[k+2],rows[k+4]
        assert abs(math.hypot(*rows[k:k+2])-1) < 1e-5
        if a != b:
            assert rows[6*t+4] and a == 0 and b == 1
            single.append(t)
        if not a and not b:
            misses.append(t)
        for leg, hit in enumerate([a,b]):
            o = 40*t+leg*20
            if hit:
                assert abs(rows[k+3+leg*2]) < 1e-5
            else:
                assert ik[o+12] < 1
            assert fk[o+9:o+13] == ik[o+9:o+13] == fixed[o+9:o+13]
            # The four bottom corners of the skinned sole track the tip's height.
            for corner in (0,1,4,5):
                v = 480*t + 24*(2+3*leg) + corner*3
                assert abs(mesh[v+1]-ik[o+7]) < 1e-5
    assert single == list(range(34)) and 164 in misses and len(misses) > 20
    assert rows[1440+95*6] > 0.6 and rows[-6] < 0
    results = {}
    for section, name in enumerate(CASES):
        start = 48*section
        full, short, slip, penetration, motion = [], [], [], [], []
        for t in range(start, start+48):
            for leg in range(2):
                o = 40*t+leg*20
                def relative(j, offset):
                    return local(rows,j,ik[j*40+leg*20+offset],ik[j*40+leg*20+offset+2])
                for corner in (0,1,4,5):
                    v = 480*t + 24*(2+3*leg) + corner*3
                    x,z = local(rows,t,mesh[v],mesh[v+2])
                    if abs(x)<=6 and abs(z)<=0.38:
                        penetration.append(max(0,-mesh[v+1]))
                if t:
                    motion.append(math.dist(ik[o+6:o+9],ik[o-34:o-31]))
                    assert abs(ik[o+14]-ik[o-26]) < 0.01001
                if ik[o+12] != 1:
                    continue
                full.append(o)
                if ik[o+13] > 1e-5:
                    short.append(o)
                assert abs(math.dist(ik[o+6:o+9],ik[o+9:o+12])-ik[o+13]) < 1e-5
                if t and ik[o-28] == 1:
                    assert math.dist(relative(t,9),relative(t-1,9)) < 1e-5
                    slip.append(math.dist(relative(t,6),relative(t-1,6)))
        def drift(a):
            return max(math.hypot(a[o+6]-a[o+9],a[o+8]-a[o+11]) for o in full)
        def corner_drift(vertices):
            # Track a material point from its first full-weight tick, including
            # a stance that started in the previous section.
            peaks = [0.0]
            for o in full:
                a = o
                while a>=40 and ik[a-28]==1:
                    a -= 40
                def corner_at(offset, corner):
                    tick, leg = divmod(offset,40)
                    v = tick*480 + 24*(2+3*(leg//20)) + 3*corner
                    return local(rows,tick,vertices[v],vertices[v+2])
                for corner in (0,1,4,5):
                    peaks.append(math.dist(corner_at(a,corner),corner_at(o,corner)))
            return max(peaks)
        free, held = corner_drift(free_mesh), corner_drift(mesh)
        if name=="Turn":
            assert free>0.1 and held<1e-5
        results[name] = dict(free_corner_m=free, locked_corner_m=held,weighted=len(full), unreachable=len(short), fk_m=drift(fk),
                             ik_m=drift(ik), fixed_m=drift(fixed), step_slip_m=max(slip),
                             max_tip_step_m=max(motion), sole_penetration_m=max(penetration))
        assert bool(short) == (name == "Overreach")
        assert drift(ik) > 0.3 if short else drift(ik) < 1e-5
    return dict(single=len(single), neither=len(misses), cases=results)


def render(data,t):
    rows = data[0]
    image = Image.new("RGB",(960,460),"#142638")
    qy,qw = rows[1440+t*6:1442+t*6]
    co,si = 1-2*qy*qy,2*qy*qw
    for side in range(2):
        panel = Image.new("RGB",(480,460),"#142638")
        draw = ImageDraw.Draw(panel)
        def project(x,y,z):
            x -= rows[t*6]
            z -= rows[t*6+2]
            depth = 0.8*x+0.6*z
            return 240+182*(0.6*x-0.8*z),374-182*(y-0.27*depth),depth+0.27*y
        def deck(x,z):
            return project(co*x+si*z,0,co*z-si*x)[:2]
        for j in range(-12,12):
            x = j*0.5
            for z,u,color in [(-0.38,0.38,"#345064" if j%2 else "#2c455b"),
                              (-0.38,-0.36,"#7298af"),(0.36,0.38,"#7298af")]:
                draw.polygon([deck(x,z),deck(x+0.5,z),deck(x+0.5,u),deck(x,u)], color)
        mesh = data[8 if side else 5][t*480:t*480+480]
        pts = [project(*mesh[j:j+3]) for j in range(0,480,3)]
        paint = (["#258b86","#419f98","#176c6b","#a4f7e6","#328e86","#68e4c6"] if side else
                 ["#bc6435","#df8743","#a55130","#ffe2a0","#d47637","#ffb263"])
        polygons = []
        for b in range(20):
            for f,face in enumerate([(0,4,6,2),(1,3,7,5),(0,1,5,4),(2,6,7,3),(0,2,3,1),(4,5,7,6)]):
                p = [pts[8*b+j] for j in face]
                color = ("#d6ffff" if b in (12,13,19) else
                         "#081421" if b in (2,5,6,7,14,16,18) else paint[f])
                polygons.append((sum(v[2] for v in p), [v[:2] for v in p], color))
        for _,points,color in sorted(polygons,key=lambda v:v[0]):
            draw.polygon(points,color)
        pose = data[1+side]
        for j in (40*t,40*t+20):
            if pose[j+12]==1:
                x,y,_ = project(*pose[j+9:j+12])
                draw.ellipse((x-17,y-6,x+17,y+6),outline="white",width=2)
        image.paste(panel,(480*side,0))
    ImageDraw.Draw(image).rectangle((478,0,481,459),"#0b1520")
    return image


def mask(image):
    return {i for i,(r,g,b) in enumerate(image.convert("RGB").get_flattened_data())
            if (r>150 and g<190 and b<110) or (g>110 and g>r+50 and g>b)}


def main():
    data, cpu = native()
    report = measure(data)
    report["revision"] = json.loads((ROOT/"sdk/sdk.lock.json").read_text())["revision"]
    report["native_us"] = cpu
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT/"web"))
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"))
        page = browser.new_page(viewport={"width":1100,"height":860})
        errors = []
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/turn.html")
        page.wait_for_function("!!window.turn",timeout=10000)
        report["browser"] = browser.version
        result = page.evaluate("""()=>{
          const flatten=d=>[d.rows,...d.poses,...d.skins];
          const ref=flatten(turn.data), times=[];
          turn.run();
          const baseline=turn.heap();
          for(let i=0;i<12;i++){
            const start=performance.now(), current=flatten(turn.run());
            times.push((performance.now()-start)*1000/240);
            if(current.some((a,j)=>a.some((v,k)=>v!==ref[j][k])))throw Error("Replay");
          }
          return {us:times.sort((a,b)=>a-b)[6],growth:turn.heap().map((n,i)=>n-baseline[i]),
            payload:ref.map(a=>new Uint8Array(a.buffer).toBase64())};
        }""")
        web = [array("f",base64.b64decode(s)) for s in result["payload"]]
        assert list(map(len,web)) == list(map(len,data))
        report["wasm_us"] = result["us"]
        report["app_growth"],report["solver_growth"] = result["growth"]
        report["max_delta"] = max(abs(x-y) for a,b in zip(data,web) for x,y in zip(a,b))
        assert result["growth"] == [0,0] and report["max_delta"] < 1e-4, report
        measure(web)
        report["overlap"] = {}
        for name,t in CASES.items():
            page.select_option("select",label=name)
            assert page.input_value("input[type=range]") == str(t)
            file = ROOT/f"turn-{name.lower()}-web.png"
            page.locator("canvas").screenshot(path=file)
            native_image = render(data,t)
            native_image.save(ROOT/f"turn-{name.lower()}-native.png")
            with Image.open(file) as capture:
                a,b = mask(native_image),mask(capture)
            score = len(a & b)/len(a | b)
            assert min(len(a),len(b)) > 9000 and score > 0.83, (len(a),len(b),score)
            report["overlap"][name] = score
        page.select_option("select",label="Turn")
        page.uncheck("input[type=checkbox]")
        free = ROOT/"turn-yaw-free.png"
        page.locator("canvas").screenshot(path=free)
        with Image.open(free) as a, Image.open(ROOT/"turn-turn-web.png") as b:
            delta = ImageChops.difference(a.convert("RGB"),b.convert("RGB"))
            bounds = delta.getbbox()
            assert bounds and bounds[0] >= 480 and bounds[1] > 210, bounds
        page.check("input[type=checkbox]")
        page.get_by_role("button",name="Play").click()
        page.wait_for_function("document.querySelector('input').value !== '126'")
        page.get_by_role("button",name="Pause").click()
        assert not errors, errors
        browser.close()
        server.shutdown()
    (ROOT/"turn.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report)


if __name__ == "__main__":
    main()
