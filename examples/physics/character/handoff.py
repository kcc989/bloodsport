"""Check the same authored clip and physical skeleton on native and WASM."""
import ctypes as c
import math
import base64
import hashlib
import os
from pathlib import Path


def inspect(hz, mass, data):
    assert all(map(math.isfinite, data))
    rows = [data[i:i+16] for i in range(0, len(data), 16)]
    release = rows[hz-1]
    angles = (.45, .45-.25, .45-.25+.35)
    goal = (sum(map(math.sin, angles)), -sum(map(math.cos, angles)))
    assert math.dist(release[4:6], goal) < 1e-5
    assert .9 < release[14] < 1
    travel = math.dist(release[4:6], rows[hz][4:6])
    assert .95 < travel*hz < 1.3
    assert max(data[12::16]) < 2e-6
    assert max(data[13::16]) < .004
    assert min(data[4::16]) < -.5
    assert rows[-1][15] == 1 and math.dist(rows[-1][10:12], goal) < 1e-5
    assert max(rows[i][15] for i in range(7*hz//2)) == 0
    print(hz, mass, "center / anchor / first dynamic displacement (m)",
          max(data[12::16]), max(data[13::16]), travel)


def recovery(lib, page, hz, mass, baseline):
    fn = lib.recovery_trace
    fn.argtypes = [c.c_uint32, c.c_float, c.c_uint32, c.c_void_p, c.c_size_t]
    fn.restype = c.c_uint32
    buf = (c.c_float*(hz*64+2))()
    assert not fn(hz, mass, 5, buf, len(buf))
    assert not fn(hz, mass, 3, buf, len(buf)-1)
    traces = {}
    for mode in (1, 2, 3, 4):
        assert fn(hz, mass, mode, buf, len(buf)) == 4*hz
        data = list(buf)
        assert fn(hz, mass, mode, buf, len(buf)) == 4*hz and list(buf) == data
        assert all(map(math.isfinite, data))
        assert max(data[12::16]) < 2e-6 and max(data[13::16]) < .004
        assert data[:16*hz-2] == baseline[:16*hz-2]
        momentum, spin = data[-2:]
        if mode == 2:
            assert momentum > 1.6 and spin > .09 and data[16*hz-2] == 0
        else:
            assert momentum < .0001 and spin < .00001
            assert abs(data[16*hz-2]-baseline[16*hz-2]) < .0001
        traces[mode] = data[:-2]
        if mode == 1:
            delta = data[-2:]
        if page:
            args = [hz, mass, mode]
            web = page.evaluate("a=>poseTrace(...a)", args)
            assert web == page.evaluate("a=>poseTrace(...a)", args)
            assert len(web) == len(data) and max(abs(x-y) for x,y in zip(data, web)) < .0001
    driven, free = traces[3], traces[4]
    assert driven[:32*hz] == free[:32*hz] == traces[1][:32*hz]
    assert driven[-6:-4] == free[-6:-4] and driven[-1] == 1
    gap = lambda row: math.dist(row[-12:-10], row[-6:-4])
    assert gap(driven) < .35*gap(free) and driven[-2] < .05
    print(hz, mass, "release delta P / spin", delta,
          "driven / passive tip gaps", gap(driven), gap(free))


def knight(lib, page):
    path = os.getenv("POSE_KNIGHT")
    if not path:
        return
    data = Path(path).read_bytes()
    assert hashlib.sha256(data).hexdigest() == "909b59f3da283192345a3d1662ced4fd1e5586b4eb36401486622c57baf2c45c"
    buf = (c.c_float*36)()
    fn = lib.knight_probe
    fn.argtypes = [c.c_char_p, c.c_size_t, c.c_void_p, c.c_size_t]
    fn.restype = c.c_uint32
    assert fn(data, len(data), buf, len(buf)) == 9
    assert all(map(math.isfinite, buf))
    peaks = [max(buf[i::4]) for i in range(4)]
    assert peaks[0] < 1e-6 and max(peaks[1:3]) < .0001 and peaks[3] > 18
    print("Knight position / velocity / angular error / peak angular speed", peaks)
    if page:
        web = page.evaluate("knightProbe", base64.b64encode(data).decode())
        assert len(web) == len(buf) and max(abs(x-y) for x,y in zip(buf, web)) < .0001


def run(lib, page=None):
    knight(lib, page)
    fn = lib.pose_trace
    fn.argtypes = [c.c_uint32, c.c_float, c.c_void_p, c.c_size_t]
    fn.restype = c.c_uint32
    for hz in (30, 60, 120):
        for mass in (1, 8):
            buf = (c.c_float*(hz*64))()
            assert fn(hz, mass, buf, len(buf)) == 4*hz
            data = list(buf)
            assert fn(hz, mass, buf, len(buf)) == 4*hz and data == list(buf)
            inspect(hz, mass, data)
            recovery(lib, page, hz, mass, data)
            if page:
                web = page.evaluate("a=>poseTrace(...a)", [hz, mass])
                assert web == page.evaluate("a=>poseTrace(...a)", [hz, mass])
                assert len(web) == len(data)
                inspect(hz, mass, web)
                error = max(abs(x-y) for x,y in zip(data, web))
                print("pose replay max error", error)
                assert error < .0001
    if page:
        page.locator("#restart").click()
        page.wait_for_function("Number(document.querySelector('#time').value)<60")
        page.locator("#release").click()
        assert "Release" in page.inner_text("#phase")
        page.locator("#rate").select_option("120")
        page.locator("#mass").select_option("1")
        assert page.locator("#time").input_value() == "450"
        page.locator("#time").fill("240")
        assert "Dynamic" in page.inner_text("#phase")
        page.locator("#time").fill("300")
        assert "Motor drive" in page.inner_text("#phase")
        page.locator("#mode").select_option("4")
        page.locator("#time").fill("300")
        assert "Dynamic" in page.inner_text("#phase")
        page.locator("#fade").click()
        assert "Visual blend" in page.inner_text("#phase")
        page.locator("#play").click()
        page.wait_for_function("document.querySelector('#time').value==='480'")


if __name__ == "__main__":
    run(c.CDLL(str(Path(__file__).with_name("motion.so").resolve())))
