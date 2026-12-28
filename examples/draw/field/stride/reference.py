"""Independent glTF influence, posed-vertex and screen motion checks."""
import json
from pathlib import Path
import struct
import numpy as np

out=Path(__file__).resolve().parents[4]/"target/stride"
blob=(out/"web/knight.glb").read_bytes()
end=20+struct.unpack_from("<I",blob,12)[0]
scene=json.loads(blob[20:end])
mesh=scene["meshes"][0]["primitives"][0]


def accessor(index,width):
    field=scene["accessors"][index]
    view=scene["bufferViews"][field["bufferView"]]
    dtype={5121:"u1",5123:"<u2",5126:"<f4"}[field["componentType"]]
    offset=end+8+view.get("byteOffset",0)+field.get("byteOffset",0)
    return np.frombuffer(blob,dtype,field["count"]*width,offset).reshape(-1,width)


points=np.column_stack([accessor(mesh["attributes"]["POSITION"],3),np.ones(3716)])
joints=accessor(mesh["attributes"]["JOINTS_0"],4)
weights=accessor(mesh["attributes"]["WEIGHTS_0"],4).astype(float)
weights/=weights.sum(axis=1,keepdims=True)
triangles=accessor(mesh["indices"],1).reshape(-1,3)


def skin(frame):
    matrices=np.fromfile(out/f"rows-{frame}.bin","<f4").reshape(2,41,3,4)
    poses=np.einsum("nv,tnvij,nj->nti",weights,matrices[:,joints],points)
    actual=np.fromfile(out/f"pose-{frame}.bin","<f4").reshape(3716,2,3)
    assert abs(actual-poses).max()<2e-6
    errors.append(abs(actual-poses).max())
    gpu=np.fromfile(out/f"palette-pose-{frame}.bin","<f4").reshape(3716,2,3)
    before=max(frame-1,0)
    def velocity(p):
        return project(p[:,1],before)-project(p[:,0],frame)
    paired.append([abs(gpu-actual).max(),abs(gpu-poses).max(),
                   abs(velocity(gpu)-velocity(poses)).max()])
    if frame==0: assert np.array_equal(gpu[:,0],gpu[:,1])
    return poses


def project(p,k):
    x,y,z=p.T
    return np.stack([320*(.58+.055*k+.27*x+.36*z),192*(1.8-.69*y),2+.224*x-.168*z],axis=1)


def raster(poses,k):
    current=project(poses[:,0],k)
    previous=project(poses[:,1],max(0,k-1))
    assert np.all(current.min(axis=0)>0) and np.all(current.max(axis=0)<[640,384,2.65])
    z=np.full((384,640),8.)
    motion=np.zeros((384,640,3))
    margin=np.zeros_like(z)
    # Orthographic projection. Interpolation weights are affine.
    for face in triangles:
        points=current[face]
        a,b,c=points[:,:2]
        det=(a[0]-c[0])*(b[1]-c[1])-(a[1]-c[1])*(b[0]-c[0])
        if abs(det)<1e-8: continue
        x0,y0=np.ceil(points[:,:2].min(axis=0)-.5).astype(int)
        x1,y1=np.ceil(points[:,:2].max(axis=0)-.5).astype(int)
        if x0>=x1 or y0>=y1: continue
        iy,ix=np.mgrid[y0:y1,x0:x1]
        x,y=ix+.5-c[0],iy+.5-c[1]
        u=((b[1]-c[1])*x-(b[0]-c[0])*y)/det
        v=((a[0]-c[0])*y-(a[1]-c[1])*x)/det
        weights=np.stack([u,v,1-u-v],axis=2)
        depth=weights@points[:,2]
        interior=weights.min(axis=2)
        visible=(depth<z[iy,ix])&(interior>=0)
        if not visible.any(): continue
        i,j=iy[visible],ix[visible]
        z[i,j]=depth[visible]
        margin[i,j]=interior[visible]
        old=weights[visible]@previous[face]
        old[:,0]-=j+.5
        old[:,1]-=i+.5
        motion[i,j]=old
    return z,margin,motion


def read(mode,k,route="stride"):
    return np.fromfile(out/f"{route}-{mode}-{k}.rgba",np.uint8).reshape(384,640,4)[:,:,:3].astype(float)


def linear(c):
    c=c/255
    return np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)


paired=[]
changes=np.zeros(5,int)
errors=[]
diffs=[]
large=edges=0
ghost=[]
body=[]
coverage=[]
for k in range(16):
    pair=skin(k)
    if k:
        assert np.array_equal(pair[:,1],last)
    last=pair[:,0]
    z,margin,motion=raster(pair,k)
    for mode in range(5):
        delta=abs(read(mode,k)-read(mode,k,"palette"))
        changes[mode]+=np.count_nonzero(delta)
        assert delta.max()<=1
    raw=read(3,k,"palette")
    coverage.append(np.count_nonzero((z<8)!=(raw[:,:,2]<255)))
    rgb=[linear(read(mode,k,"palette")) for mode in (0,1,2,4)]
    inside=margin>.06
    if not k:
        assert all(np.array_equal(v,rgb[0]) for v in rgb)
        assert not raw[inside].any()
    else:
        decoded=np.dstack([raw[:,:,:2]-128,raw[:,:,2]/96])
        diffs.append(abs(decoded[inside]-motion[inside]))
        # Count large projection disagreements near a silhouette or depth discontinuity.
        bad=diffs[-1][:,:2].max(axis=1)>1.0
        large+=bad.sum()
        neighbors=np.lib.stride_tricks.sliding_window_view(np.pad(z,1,mode="edge"),(3,3))
        edges+=(np.ptp(neighbors[inside][bad],axis=(1,2))>.02).sum()
        cleared=was_inside&(z==8)&(raw[:,:,2]==255)
        assert cleared.sum()>300
        for pixels,stats in [(cleared,ghost),(inside,body)]:
            stats.append([np.sqrt(np.mean((v[pixels]-rgb[0][pixels])**2)) for v in rgb[1:]])
    was_inside=inside
err=np.concatenate(diffs)
print("palette maximums vs CPU, float64, projected float64",np.max(paired,axis=0))
print("changed channel counts",changes)
assert np.all(np.max(paired,axis=0)<[2e-6,2e-6,.001])
print("vertex max",max(errors),"mask disagreement",coverage)
print(len(err),"motion samples, mean",err.mean(axis=0),"p99",np.percentile(err,99,axis=0),"max",err.max(axis=0))
print("uncovered",np.mean(ghost,axis=0),"visible",np.mean(body,axis=0))
print("above one pixel",large,"including near depth boundaries",edges)
assert max(coverage)<50 and len(err)>300000
assert (np.percentile(err,99,axis=0)<[.55,.55,.007]).all()
assert large<.001*len(err)
paired,unchecked,rigid=np.mean(ghost,axis=0)
assert paired==0 and unchecked>.2 and rigid==0
paired,unchecked,rigid=np.mean(body,axis=0)
assert paired<.1 and paired<.7*rigid
