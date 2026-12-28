"""Optional native compute parity with the installed lit shader."""
import struct

import numpy as np

import asset_gpu


def compare(bind, offsets, count, joints, weights, cpu):
    n = 3716
    view = bytearray(3232)
    struct.pack_into("<f4I", view, 92, 2.0, n, count, 0, 41)
    out = asset_gpu.morph_skin(view, bind, joints, weights, offsets, count*n)
    expected = np.ctypeslib.as_array(cpu)
    split = count*n*4
    assert np.array_equal(out[3:split:4].view("u4"), expected[3:split:4].view("u4"))
    assert np.array_equal(out[split+7::8], expected[split+7::8])
    peak = np.abs(out-expected).max()
    assert peak < 1e-4, peak
    print("native compute peak", count, peak, flush=True)
