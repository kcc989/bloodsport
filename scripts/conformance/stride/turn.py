"""Measure and render public solver queries and skinned output in an installed lab."""
from array import array
import base64
import csv
import ctypes as c
import hashlib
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
    assert not lib.stride_turn(rows, 2880, pose, 9600, 5, mesh, 115200)
    times = []
    for _ in range(13):
        start = perf_counter_ns()
        assert lib.stride_orbit(rows, 2880) == 240
        poses, meshes = [], []
        for mode in range(5):
            assert lib.stride_turn(rows, 2880, pose, 9600, mode, mesh, 115200) == 240
            assert rows[-1] == pose[-1] == mesh[-1] == -42
            poses.append(bytes(pose)[:-4])
            meshes.append(bytes(mesh)[:-4])
        times.append((perf_counter_ns()-start)/240000)
        packet = [bytes(rows)[:-4], *poses[:4], *meshes[:4], poses[4], meshes[4]]
        if len(times) == 1:
            reference = packet
        assert packet == reference
    return [array("f", b) for b in packet], sorted(times[1:])[6]


def local(rows, t, x, z):
    y,w = rows[1440+6*t:1442+6*t]
    co,si = 1-2*y*y,2*y*w
    return co*x-si*z, si*x+co*z


def measure(data):
    rows, fk, ik, fixed, locked, _, free_mesh, _, mesh = data[:9]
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


def transitions(data):
    """Use one physical replay and unchanged stance goals for both policies."""
    rows, base, mesh, limited, skin = (data[i] for i in (0,4,8,9,10))
    for o in range(0,9600,20):
        assert base[o+9:o+13] == limited[o+9:o+13]  # anchor and blend weight
        assert base[o+16:o+20] == limited[o+16:o+20]  # physical root and contact
        assert base[o+14] == limited[o+14]  # visual drop
        assert abs(base[o+13]-limited[o+13]) < 1e-5
        if limited[o+12] == 1:
            # A smooth release must not quietly change the next planted mesh.
            tick, offset = divmod(o,40)
            first = 480*tick+24*(2+3*(offset//20))
            for i in range(first,first+24,3):
                assert math.dist(mesh[i:i+3],skin[i:i+3]) < 1e-5
        for j in (o,o+3):
            assert abs(math.dist(limited[j:j+3],limited[j+3:j+6])-0.48)<1e-5
    # A ray can recover before the sphere contacts the deck. Contacts are those from the start of a tick.
    assert not rows[175*6+1442] and rows[176*6+1442]
    assert not rows[177*6+4] and rows[178*6+4]
    def window(pose,vertices,begin,end):
        tip, sole, knee, penetration, reach, miss, drift, raised = [], [], [], [], [], [], [], []
        for t in range(begin,end):
            for leg in (0,1):
                o = 40*t+20*leg
                point = pose[o+6:o+9]
                tip.append((math.dist(point,pose[o-34:o-31]),t,leg))
                knee.append(math.dist(pose[o+3:o+6],pose[o-37:o-34]))
                if pose[o+12]==1:
                    error = math.dist(point,pose[o+9:o+12])
                    assert abs(error-pose[o+15]) < 1e-5
                    (miss if pose[o+13]>1e-5 else reach).append(error)
                    drift.append(math.hypot(point[0]-pose[o+9],point[2]-pose[o+11]))
                    raised.append(point[1])
                for corner in (0,1,4,5):
                    i = t*480 + (2+3*leg)*24 + corner*3
                    v = vertices[i:i+3]
                    sole.append(math.dist(v,vertices[i-480:i-477]))
                    assert abs(v[1]-point[1]) < 1e-5
                    x,z = local(rows,t,v[0],v[2])
                    if abs(x)<=6 and abs(z)<=0.38:
                        penetration.append(max(0,-v[1]))
        peak,tick,leg = max(tip)
        return dict(tip_step_m=peak,tick=tick,leg=leg,sole_step_m=max(sole),
                    knee_step_m=max(knee),penetration_m=max(penetration,default=0),
                    reachable=len(reach),unreachable=len(miss),reachable_error_m=max(reach,default=0),
                    unreachable_error_m=max(miss,default=0),drift_m=max(drift,default=0),
                    lift_m=max(raised,default=0))
    result = {}
    for name,a,b in [("edge",1,48),("reversal",48,96),("turn",96,144),
                     ("jump",144,192),("landing",174,183),("overreach",192,240)]:
        before,after = window(base,mesh,a,b),window(limited,skin,a,b)
        assert before["reachable"] == after["reachable"]
        assert before["unreachable"] == after["unreachable"]
        for key in ("tip_step_m","sole_step_m","knee_step_m","penetration_m"):
            assert after[key] < before[key], (name,key,before,after)
        assert after["reachable_error_m"] < 1e-5 and after["tip_step_m"] < 0.12501
        assert after["penetration_m"] < 0.002
        if name == "overreach":
            assert after["unreachable"] == 28 and after["drift_m"] > 0.38
        result[name] = dict(original=before,limited=after)
    def rms(values):
        return math.sqrt(sum(x*x for x in values)/len(values))
    full = [o for o in range(0,9600,20) if limited[o+12]==1]
    def metrics(offsets):
        return dict(count=len(offsets),
                    horizontal_m=rms([math.hypot(limited[o+6]-limited[o+9],
                                                 limited[o+8]-limited[o+11]) for o in offsets]),
                    spatial_m=rms([math.dist(limited[o+6:o+9],limited[o+9:o+12]) for o in offsets]))
    result["rms"] = dict(all=metrics(full),reachable=metrics([o for o in full if limited[o+13]<=1e-5]),
                         unreachable=metrics([o for o in full if limited[o+13]>1e-5]))
    return result


def export_trace(data):
    # Both hosts have already agreed on these values before writing a common trace.
    with (ROOT/"release.csv").open("w",newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["tick","leg","root_contact","root_height_m","ray_hit","weight",
                         "reach_shortfall_m","raw_tip_step_m","limited_tip_step_m",
                         "raw_sole_low_m","limited_sole_low_m","limited_sole_step_m"])
        rows = data[0]
        for t in range(240):
            for leg in (0,1):
                o = 40*t+leg*20
                def step(buf,j,stride):
                    return math.dist(buf[j:j+3],buf[j-stride:j-stride+3]) if t else 0.0
                points = [t*480+24*(2+3*leg)+3*c for c in (0,1,4,5)]
                writer.writerow([t,leg,rows[t*6+4],rows[t*6+1],rows[1442+t*6+leg*2],
                                 data[9][o+12],data[9][o+13],step(data[4],o+6,40),step(data[9],o+6,40),
                                 min(data[8][j+1] for j in points),min(data[10][j+1] for j in points),
                                 max(step(data[10],j,480) for j in points)])


def render(data,t,compare=False):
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
            a,b = (0.96,0.28) if compare else (0.6,0.8)
            depth = b*x+a*z
            return 240+182*(a*x-b*z),374-182*(y-0.27*depth),depth+0.27*y
        def deck(x,z):
            return project(co*x+si*z,0,co*z-si*x)[:2]
        for j in range(-12,12):
            x = j*0.5
            for z,u,color in [(-0.38,0.38,"#345064" if j%2 else "#2c455b"),
                              (-0.38,-0.36,"#7298af"),(0.36,0.38,"#7298af")]:
                draw.polygon([deck(x,z),deck(x+0.5,z),deck(x+0.5,u),deck(x,u)], color)
        mesh_index = (10 if side else 8) if compare else (8 if side else 5)
        mesh = data[mesh_index][t*480:t*480+480]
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
        pose = data[(9 if side else 4) if compare else 1+side]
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
    report["transitions"] = transitions(data)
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
          const flatten=d=>[d.rows,...d.poses.slice(0,4),...d.skins.slice(0,4),d.poses[4],d.skins[4]];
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
        assert transitions(web) == report["transitions"]
        assert all(x.tobytes()==y.tobytes() for x,y in zip(web,data))
        report["trace_sha256"] = hashlib.sha256(b"".join(x.tobytes() for x in data)).hexdigest()
        export_trace(data)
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
        page.uncheck("#yaw")
        free = ROOT/"turn-yaw-free.png"
        page.locator("canvas").screenshot(path=free)
        with Image.open(free) as a, Image.open(ROOT/"turn-turn-web.png") as b:
            delta = ImageChops.difference(a.convert("RGB"),b.convert("RGB"))
            bounds = delta.getbbox()
            assert bounds and bounds[0] >= 480 and bounds[1] > 210, bounds
        page.check("#yaw")
        page.check("#compare")
        assert page.input_value("input[type=range]") == "238"
        assert page.is_disabled("#yaw")
        for label,t in [("release",238),("landing",177),("pivot",112)]:
            page.evaluate("t=>turn.show(t)",t)
            assert "versus" in page.inner_text("#travel")
            file = ROOT/f"{label}-web.png"
            page.locator("canvas").screenshot(path=file)
            native_image = render(data,t,compare=True)
            native_image.save(ROOT/f"{label}-native.png")
            with Image.open(file) as capture:
                a,b = mask(native_image),mask(capture)
            score = len(a & b)/len(a | b)
            assert min(len(a),len(b)) > 9000 and score > 0.83, (len(a),len(b),score)
            report["overlap"][label] = score
        page.check("#slow")
        page.get_by_role("button",name="Play").click()
        page.wait_for_function("Number(document.querySelector('input').value)>=115")
        page.get_by_role("button",name="Pause").click()
        page.uncheck("#slow")
        page.uncheck("#compare")
        page.evaluate("turn.show(126)")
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
