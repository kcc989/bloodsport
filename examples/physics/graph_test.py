"""Write in one process, then validate and simulate in an independent reader."""
import ctypes as c
from pathlib import Path
from scenes import terrain, pendulum
import subprocess
import sys

lib = c.CDLL(str(Path(sys.argv[1]).resolve()))
path = Path(sys.argv[2]) / "mechanism.bpsc"
lib.rig_bytes.argtypes = [c.c_float, c.c_void_p, c.c_size_t]
lib.rig_valid.argtypes = [c.c_void_p, c.c_size_t]
lib.terrain_test.argtypes = lib.rig_valid.argtypes
lib.rig_load.argtypes = [c.c_void_p, c.c_size_t, c.c_void_p, c.c_size_t]

if len(sys.argv) == 3:
    path.with_name("terrain.bpsc").write_bytes(terrain())
    path.with_name("pendulum.bpsc").write_bytes(pendulum())
    data = (c.c_uint8 * 4096)()
    n = lib.rig_bytes(0.65, data, len(data))
    assert 0 < n <= len(data)
    assert lib.rig_bytes(0.65, data, n-1) == 0
    path.write_bytes(bytes(data[:n]))
    subprocess.run([sys.executable, *sys.argv, "reader"], check=True)
else:
    probe = path.with_name("pendulum.bpsc").read_bytes()
    assert lib.rig_valid(probe,len(probe)) == 1
    ground = path.with_name("terrain.bpsc").read_bytes()
    assert lib.rig_valid(ground,len(ground)) == 1
    assert lib.terrain_test(ground,len(ground)) == 1
    raw = path.read_bytes()
    n = len(raw)
    assert raw[:8] == b'BPSC\x02\0\0\0'
    data = (c.c_uint8 * (n+1))()
    data[:n] = raw
    frames = (c.c_float * 65160)()
    assert lib.rig_valid(data,n) == 1
    assert lib.rig_load(data,n,frames,len(frames)) == 180
    assert frames[44*362] > 0.60 and frames[134*362] < -0.60
    for length in [*range(n),n+1]:
        assert lib.rig_valid(data,length) == 0
    verdicts = bytearray()
    for i in range(n):
        for bit in range(8):
            data[i] ^= 1 << bit
            verdicts.append(lib.rig_valid(data,n))
            data[i] ^= 1 << bit
    assert 0 < sum(verdicts) < len(verdicts)
    path.with_suffix('.checks').write_bytes(verdicts)
    print(f'BPSC 2: {n} bytes, 180 frames in fresh process, {len(verdicts)} mutations')
