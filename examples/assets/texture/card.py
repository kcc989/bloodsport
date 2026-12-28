"""Synthetic foliage with hostile transparent RGB. No external assets."""
import ctypes as c
from hashlib import sha256
from pathlib import Path

import numpy as np


def foliage():
    y,x = np.mgrid[:128,:128]+.5
    x -= 64
    mask = (abs(x)<1.6) & (y>=11) & (y<124)
    for row in range(8):
        fraction = (abs(x)-.5)/(22+row*4)
        height = 20+row*13-16*fraction
        mask |= (fraction>0)&(fraction<1)&(abs(y-height)<(4+row*.24)*np.maximum(0,np.sin(np.pi*fraction))**.75)
    return np.where(mask[:,:,None],[0,255,80,255],[255,0,255,0]).astype(np.uint8)


def project(alpha,side=128):
    # Bilinear coverage independent of the integer cooker.
    t = np.clip((np.arange(side)+.5)*len(alpha)/side-.5,0,len(alpha)-1)
    a = t.astype(int)
    b = np.minimum(a+1,len(alpha)-1)
    r = t-a
    h = (1-r)*alpha[:,a]+r*alpha[:,b]
    return ((1-r[:,None])*h[a]+r[:,None]*h[b])>=128


def check_card(sample):
    source = foliage()
    Path("web/card.bin").write_bytes(source.tobytes())
    shader = Path("web/card.wgsl").read_bytes()
    cook = c.CDLL("./libreader.so").card_plan
    cook.argtypes = [c.c_void_p,c.c_size_t,c.c_uint]+[c.c_void_p,c.c_size_t]*3
    records = []
    for correct in [0,1]:
        ops = np.zeros((7,8),np.uint32)
        buf = np.empty(87380,np.uint8)
        stats = np.zeros((8,3),np.uint32)
        n = cook(source.ctypes.data,source.size,correct,buf.ctypes.data,buf.size,
                 ops.ctypes.data,7,stats.ctypes.data,stats.size)
        assert n==8
        if not correct:
            raw = buf.copy()
        taps = np.empty((8,128,128,4),np.uint8)
        sample(ops.ctypes.data,buf.ctypes.data,buf.size,shader,taps.ctypes.data,n)
        offset = 0
        holdout = []
        for i in range(8):
            size = 128>>i
            end = offset+size*size*4
            original = raw[offset:end].reshape(size,size,4).astype(np.int64)
            level = buf[offset:end].reshape(size,size,4)
            offset = end
            mask = project(level[:,:,3])
            holdout.append(int(project(level[:,:,3],93).sum()))
            passed = taps[i,:,:,3]>0
            disagree = (mask!=passed).sum()
            assert disagree<=8,(i,disagree)
            if correct:
                before,after,gain = map(int,stats[i])
                assert before==project(original[:,:,3]).sum() and after==mask.sum()
                assert abs(after-target)<=abs(before-target)
                expected = original.copy()
                expected[:,:,3] = np.minimum(255,(original[:,:,3]*gain+128)//256)
                expected[:,:,:3] = (original[:,:,:3]*expected[:,:,3:]+127)//255
                assert np.array_equal(expected,level)
                assert not level[:,:,0].any() and not taps[i,:,:,0].any()
                # Verify the gain reaches the best count on either side
                # of the target using an independent lower-bound search.
                def count(g):
                    return int(project(np.clip(np.floor(original[:,:,3]*g/256+.5),0,255)).sum())
                lo,hi = 0,2048
                while lo<hi:
                    mid = (lo+hi)//2
                    if count(mid)<target:
                        lo = mid+1
                    else:
                        hi = mid
                assert abs(after-target)==min(abs(count(g)-target) for g in [lo,max(0,lo-1)])
            elif i==0:
                target = int(mask.sum())
            print("card",correct,i,"projected",int(passed.sum()),"reference mismatch",int(disagree),
                  "texels",int((level[:,:,3]>=128).sum()),"of",size*size)
        print("93-square independent projection",correct,holdout)
        counts = (taps[:,:,:,3]>0).sum(axis=(1,2))
        if not correct:
            raw93 = np.array(holdout)
            baseline = counts
        else:
            assert abs(counts-target).sum()<abs(baseline-target).sum()
            assert abs(np.array(holdout)-raw93[0]).sum()<abs(raw93-raw93[0]).sum()
        records.append(dict(digest=sha256(buf).hexdigest(),pixels=sha256(taps).hexdigest()))
    return records
