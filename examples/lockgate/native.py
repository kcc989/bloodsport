from pathlib import Path
import ctypes as c
import json
import math
from time import perf_counter
folder=Path(__file__).resolve().parents[2]/"target/lockgate"
lib=c.CDLL(str(folder/"run.so"))
recipe=lib.lockgate_recipe
recipe.argtypes=[c.c_void_p,c.c_size_t]
buf=(c.c_uint8*1024)()
size=recipe(buf,len(buf))
assert 0<size<=len(buf)
(folder/"lock.bsn").write_bytes(bytes(buf[:size]))
replacement=lib.lockgate_replacement
replacement.argtypes=recipe.argtypes
size=replacement(buf,len(buf))
assert 0<size<=len(buf)
(folder/"next.bsn").write_bytes(bytes(buf[:size]))
run=lib.lockgate_run
run.argtypes=[c.c_uint32,c.c_uint32,c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
run.restype=c.c_bool
trace=(c.c_float*20000)()
stats=(c.c_float*10)()
start=perf_counter()
assert run(0,0,trace,len(trace),stats,len(stats))
print("native ms",1000*(perf_counter()-start),list(stats))
# Find actual overlap and verify that transitions reflect the solver position.
min_distance=100
for step in range(1000):
    for i in range(4):
        at=20*step+5*i
        x,y,z,phase,held=trace[at:at+5]
        assert all(math.isfinite(v) for v in (x,y,z))
        if step<285:
            assert x<=10.67 and phase==0
        if step:
            old=trace[at-17]
            assert phase-old in (0,1)
            if phase!=old:
                expected=(13,17,22)[int(old)]
                assert abs(x-expected)<.2
            assert math.dist((x,z),(trace[at-20],trace[at-18]))<.09
        for j in range(i):
            other=20*step+5*j
            min_distance=min(min_distance,math.dist((x,y,z),trace[other:other+3]))
print("minimum center distance",min_distance)
assert min_distance>.44
(folder/"metrics.json").write_text(json.dumps(list(stats)))
(folder/"native.bin").write_bytes(bytes(trace))
assert min(stats[:6])>0 and stats[6]==stats[7]==4 and stats[8]<0.05 and stats[9]>0.2
sound=lib.lockgate_sound
sound.argtypes=[c.c_void_p,c.c_size_t,c.c_float,c.c_float,c.c_bool,c.c_void_p,c.c_size_t]
sound.restype=c.c_bool
pcm=(c.c_float*1920000)()
start=perf_counter()
assert sound(trace,len(trace),12,1,False,pcm,len(pcm))
print("native audio ms",1000*(perf_counter()-start))
(folder/"native.pcm").write_bytes(bytes(pcm))
assert sound(trace,len(trace),12,1,True,pcm,len(pcm))
(folder/"scripted.pcm").write_bytes(bytes(pcm))

works=lib.lockgate_works_recipe
works.argtypes=recipe.argtypes
size=works(buf,len(buf))
assert 0<size<=len(buf)
(folder/"works.bsn").write_bytes(bytes(buf[:size]))
