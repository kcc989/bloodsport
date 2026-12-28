"""Check the same authored clip and physical skeleton on native and WASM."""
import ctypes as c
import math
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


def run(lib, page=None):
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
        page.locator("#fade").click()
        assert "Visual blend" in page.inner_text("#phase")
        page.locator("#play").click()
        page.wait_for_function("document.querySelector('#time').value==='480'")


if __name__ == "__main__":
    run(c.CDLL(str(Path(__file__).with_name("motion.so").resolve())))
