"""Independent CPU raster and projective correspondence for the paper mesh."""
import numpy as np
from transit_test import raw,linear,rmse


def pose(frame):
    shot,k=divmod(frame,8)
    t=[0,.18,.52,.84,1,.71,.30,.05][k]
    p=np.array([[-74,-21,0],[-42,3,0],[22,2,0],[4,22,0],[49,-36,0],
                [61,-35,0],[83,-25,0],[-79,-95,-.8],[-22,-36,-.4],
                [-10,6,0],[-54,-104,.8],[16,-48,.4]],float)
    for idx,gain in ((7,t),(8,t/2),(10,t),(11,t/2)):
        p[idx,:2]+=np.array([21,167])*gain
        p[idx,2]*=1-.7*gain
    p[:,:2]+=[172+115*shot+23*k,140+125*shot-3*k]
    return p


def raster(scale,frame):
    # Homogeneous XY in design pixels relative to the optical center.
    p=pose(frame)
    old=pose(frame-1 if frame%8 else frame)
    w=1+p[:,2]/4
    center=np.array([320,192])
    xy=((p[:,:2]-center)/w[:,None]+center)*scale/2
    depth=np.full((192*scale,320*scale),8.)
    expected=np.zeros((*depth.shape,3))
    margin=np.zeros_like(depth)
    faces=[[1,2,3],[3,2,4],[3,4,5],[4,5,6],[1,7,8],[1,8,9],[2,10,11],[2,11,9],[0,1,3]]
    for face in faces[:9-frame//8]:
        tri=xy[face]
        x0,y0=np.floor(tri.min(axis=0)).astype(int)
        x1,y1=np.ceil(tri.max(axis=0)).astype(int)
        y,x=np.mgrid[y0:y1,x0:x1]
        samples=np.stack([x.ravel()+.5,y.ravel()+.5,np.ones(x.size)],1)
        bary=samples@np.linalg.inv(np.column_stack([tri,np.ones(3)]))
        weights=bary/w[face]
        weights/=weights.sum(axis=1,keepdims=True)
        d=2*weights@w[face]
        visible=(bary.min(axis=1)>=0)&(d<depth[y,x].ravel())
        iy,ix=y.ravel()[visible],x.ravel()[visible]
        depth[iy,ix]=d[visible]
        margin[iy,ix]=bary[visible].min(axis=1)
        prior=weights[visible]@old[face]
        z=2+prior[:,2]/2
        screen=((prior[:,:2]-center)*2/z[:,None]+center)*scale/2
        expected[iy,ix,:2]=screen-samples[visible,:2]
        expected[iy,ix,2]=z
    return depth,margin,expected


def metrics(out,scale):
    residual=[]
    uncovered=[]
    difference=[]
    for frame in range(16):
        depth,margin,expected=raster(scale,frame)
        rgb=raw(out,scale,3,frame,"flight").astype(float)
        radiance=[linear(raw(out,scale,m,frame,"flight")) for m in (0,1,2,4)]
        interior=margin>.03
        if frame%8==0:
            assert not rgb[interior].any()
            assert all(np.array_equal(c,radiance[0]) for c in radiance)
        else:
            decoded=np.dstack([(rgb[:,:,:2]-128)/[2,1],rgb[:,:,2]/96])
            difference.append(abs(decoded[interior]-expected[interior]))
            empty=(depth==8)&(previous>.03)&(rgb[:,:,2]==255)
            assert empty.sum()>40
            uncovered.append([rmse(c[empty],radiance[0][empty]) for c in radiance])
            wings=interior&(abs(depth-2)>.02)
            residual.append([rmse(c[wings],radiance[0][wings]) for c in radiance])
        previous=margin
    err=np.concatenate(difference)
    ghost=np.mean(uncovered,axis=0)
    wing=np.mean(residual,axis=0)
    print("flight",scale,len(err),"samples, max",err.max(axis=0),"mean",err.mean(axis=0),
          "uncovered",ghost,"wing",wing)
    # The debug display stores half-pixel X, whole-pixel Y and 1/96
    # depth units. Include half-float storage and raster interpolation.
    assert len(err)>1800*scale*scale
    assert (err.max(axis=0)<[.55,.95,.012]).all()
    assert (err.mean(axis=0)<[.14,.4,.003]).all()
    assert ghost[1]==0 and ghost[2]>.2
    assert wing[1]<.02 and wing[1]<.6*wing[2]
