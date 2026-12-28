"""Independent float64 floor-ray oracle for the KayKit local light fixture."""
import math

import numpy as np


def verify_lamps(images):
    def unit(v):
        return v / np.linalg.norm(v)

    def smooth(t):
        x = max(0, min(t, 1))
        return x*x*(3-2*x)

    def smith(c):
        return 2*c / (c+math.hypot(.64*math.sqrt(max(0,1-c*c)), c))

    def diffuse_specular(l, v):
        h=unit(l+v)
        nl,nv=l[1],v[1]
        f=.04+.96*(1-np.clip(h@v,0,1))**5
        distribution=.64**2/(math.pi*(1+h[1]**2*(.64**2-1))**2)
        return (1-f)*base*nl/math.pi+f*distribution*smith(nl)*smith(nv)/(4*nv)

    eye=np.array([0,2.5,4.5])
    forward=unit(np.array([0,-1.35,-4.5]))
    right=np.array([1,0,0])
    up=np.cross(right,forward)
    axis=unit(np.array([.3,-1,-.5]))
    sources=[
        ([-1.4,2.8,1.5],[29,9.5,2.2],.16),
        ([1.55,1.6,.4],[.6,5.2,13],.25),
        ([.3,2.4,-1.2],[8,1,3],.25),
        ([.1,1.8,2.6],[2.5,2,1.8],.36)]
    base=np.array([.085,.14,.22])
    counts=[0,0,0]
    peak=0
    for py in range(240,500,16):
        for px in [*range(20,360,24),*range(608,956,24)]:
            ray=forward+((px+.5-480)*right+(270-py-.5)*up)/(270*2.45)
            point=eye-ray*eye[1]/ray[1]
            light=base*[.035,.055,.095]
            for count in range(5):
                if count:
                    pos,intensity,soft=sources[count-1]
                    delta=pos-point
                    l=unit(delta)
                    cone=1
                    if count==1:
                        cone=smooth((-l@axis-.76)/.14)
                        counts[0 if cone==0 else 2 if cone==1 else 1]+=1
                    light+=diffuse_specular(l,unit(-ray))*intensity*cone/(soft+delta@delta)
                if count not in images:
                    continue
                x=light*1.2
                fade=smooth((np.linalg.norm(point)-2)/4.3)
                rgb=(1-fade)*x/(1+x)+fade*np.array([.003936,.007851,.019607])
                encoded=np.where(rgb<=.0031308,12.92*rgb,1.055*rgb**(1/2.4)-.055)
                delta=np.abs(np.rint(255*encoded)-images[count].getpixel((px,py)))
                peak=max(peak,int(delta.max()))
                assert delta.max()<=1,(count,px,py,delta)
    assert min(counts)>10,counts
    print("lamp floor rays outside/edge/inside",counts,"peak",peak)
