"""Independent glTF influence, posed-vertex and screen motion checks."""
import argparse
import json
from pathlib import Path
import struct
import numpy as np

parser=argparse.ArgumentParser()
parser.add_argument("--swiftshader",action="store_true",
                    help="require the observed four-bit SwiftShader coverage model")
strict=parser.parse_args().swiftshader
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


def near(k):
    return 1.65+.055*min(k,16-k)


def fixed_weights(p,ix,iy,grid,det):
    # Exact signed edge equations on a fixed grid. For clockwise faces
    # in Y-down coordinates, top edges go right and left edges go up.
    xy=np.rint(p*grid).astype(np.int64)
    x,y=ix*grid+grid//2,iy*grid+grid//2
    sign=1 if det>0 else -1
    edges=[]
    inside=np.ones(ix.shape,bool)
    for a,b in ((1,2),(2,0),(0,1)):
        dx,dy=(xy[b]-xy[a])*sign
        edge=dx*(y-xy[a,1])-dy*(x-xy[a,0])
        include=dy<0 or (dy==0 and dx>0)
        inside &= (edge>=0 if include else edge>0)
        edges.append(edge)
    return np.stack(edges,axis=2)/(abs(det)*grid**2),inside


def clipped_faces(current,plane):
    # Sutherland-Hodgman clipping. Preserve original triangle identity
    # across the fan so we can evaluate the original interpolation planes.
    for index,face in enumerate(triangles):
        tri=current[face]
        if tri[:,2].max()<plane: continue
        if tri[:,2].min()>=plane:
            yield index,tri
            continue
        polygon=[]
        a=tri[-1]
        for b in tri:
            if (a[2]<plane)!=(b[2]<plane):
                polygon.append(a+(b-a)*((plane-a[2])/(b[2]-a[2])))
            if b[2]>=plane: polygon.append(b)
            a=b
        for i in range(1,len(polygon)-1):
            yield index,np.array([polygon[0],polygon[i],polygon[i+1]])


def raster(poses,k,grid=0,mirror=False):
    current=project(poses[:,0],k)
    previous=project(poses[:,1],max(0,k-1))
    assert np.all(current.min(axis=0)>0) and np.all(current.max(axis=0)<[640,384,2.65])
    if mirror:
        current[:,0]=640-current[:,0]
        previous[:,0]=640-previous[:,0]
    faces=clipped_faces(current,near(k)) if grid and mirror else (
        (i,current[f]) for i,f in enumerate(triangles))
    if grid:
        snapped=current.copy()
        snapped[:,:2]=np.rint(current[:,:2]*grid)/grid
    z=np.full((384,640),8.)
    motion=np.zeros((384,640,3))
    margin=np.zeros_like(z)
    # Orthographic projection. Interpolation weights are affine.
    owner=np.full(z.shape,-1,int)
    for index,points in faces:
        face=triangles[index]
        if grid:
            points=points.copy()
            points[:,:2]=np.rint(points[:,:2]*grid)/grid
        a,b,c=points[:,:2]
        det=(a[0]-c[0])*(b[1]-c[1])-(a[1]-c[1])*(b[0]-c[0])
        if abs(det)<1e-8: continue
        x0,y0=np.ceil(points[:,:2].min(axis=0)-.5).astype(int)
        x1,y1=np.ceil(points[:,:2].max(axis=0)-.5).astype(int)
        if x0>=x1 or y0>=y1: continue
        iy,ix=np.mgrid[y0:y1,x0:x1]
        if grid:
            weights,covered=fixed_weights(points[:,:2],ix,iy,grid,det)
        else:
            x,y=ix+.5-c[0],iy+.5-c[1]
            u=((b[1]-c[1])*x-(b[0]-c[0])*y)/det
            v=((a[0]-c[0])*y-(a[1]-c[1])*x)/det
            weights=np.stack([u,v,1-u-v],axis=2)
            covered=weights.min(axis=2)>=0
        old_points=previous[face]
        if grid and mirror:
            # Alternative model: clip coverage only, then evaluate the
            # source triangle's planes at the covered samples.
            points=snapped[face]
            a,b,c=points[:,:2]
            det=(a[0]-c[0])*(b[1]-c[1])-(a[1]-c[1])*(b[0]-c[0])
            if det==0: continue
            weights,_=fixed_weights(points[:,:2],ix,iy,grid,det)
        depth=weights@points[:,2]
        interior=weights.min(axis=2)
        visible=(depth<z[iy,ix])&covered
        if mirror and not grid: visible &= depth>=near(k)
        if not visible.any(): continue
        i,j=iy[visible],ix[visible]
        owner[i,j]=index
        z[i,j]=depth[visible]
        margin[i,j]=interior[visible]
        old=weights[visible]@old_points
        old[:,0]-=j+.5
        old[:,1]-=i+.5
        motion[i,j]=old
    return z,margin,motion,owner


def read(mode,k,route="stride"):
    return np.fromfile(out/f"{route}-{mode}-{k}.rgba",np.uint8).reshape(384,640,4)[:,:,:3].astype(float)


def linear(c):
    c=c/255
    return np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)


def clip_check(pair,k):
    # Orthographic z varies affinely on the original triangle. Testing the
    # interpolated depth at each center avoids generating the GPU's clipped
    # triangle fan and is independent of the fixed-point coverage experiment.
    z,margin,motion,_=raster(pair,k,mirror=True)
    debug=read(5,k,"palette")
    gpu_mask=debug[:,:,2]<255
    cpu_mask=z<8
    misses=np.count_nonzero(gpu_mask!=cpu_mask)
    fixed,_,predicted,_=raster(pair,k,16,True)
    covered=fixed<8
    mask_diff=np.count_nonzero(covered!=gpu_mask)
    if strict: assert mask_diff==0
    if k==0:
        assert not debug[gpu_mask].any()
        return
    # Evaluate rejection and motion inside the reference face, without
    # selecting pixels by their GPU output. Keep a depth guard at both cuts.
    inside=(margin>.06)&(z>near(k)+.002)
    invalid=inside&(motion[:,:,2]<near(k-1)-.002)
    valid=inside&(motion[:,:,2]>near(k-1)+.002)
    error=abs(debug[valid,:2]-128-motion[valid,:2])
    depth_error=abs(debug[valid,2]/96-motion[valid,2])
    rejected=np.count_nonzero(np.any(debug[invalid]!=0,axis=1))
    lost=np.count_nonzero(debug[valid,2]==0)
    clipped=np.count_nonzero(~cpu_mask & (read(3,k,"palette")[:,::-1,2]<255))
    large=(error.max(axis=1)>1).sum()
    keep=covered&(predicted[:,:,2]>=near(k-1))
    validity_diff=np.count_nonzero(keep!=(gpu_mask&(debug[:,:,2]>0)))
    grid_error=abs(debug[keep,:2]-128-predicted[keep,:2])
    return ([misses,valid.sum(),invalid.sum(),rejected,lost,large,clipped],
            error,depth_error,[mask_diff,validity_diff,keep.sum()],grid_error)


snapped=[]
grid_coverage=[]
repair=[]
clip_stats=[]
paired=[]
changes=np.zeros(6,int)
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
    z,margin,motion,owner=raster(pair,k)
    fixed,_,predicted,ids=raster(pair,k,16)
    clip=clip_check(pair,k)
    if clip: clip_stats.append(clip)
    for mode in range(6):
        delta=abs(read(mode,k)-read(mode,k,"palette"))
        changes[mode]+=np.count_nonzero(delta)
        assert delta.max()<=1
    raw=read(3,k,"palette")
    grid_coverage.append(np.count_nonzero((fixed<8)!=(raw[:,:,2]<255)))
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
        # Preserve the exact same interior sample set. Treat clear pixels
        # as stationary background, whose blue channel saturates at 255.
        change=abs(decoded[inside,:2]-predicted[inside,:2])
        snapped.append(change)
        for (i,j),delta in zip(np.argwhere(inside)[bad],change[bad]):
            repair.append([k,int(j),int(i),int(owner[i,j]),int(ids[i,j]),float(max(delta))])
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

fixed_error=np.concatenate(snapped)
print("grid mask differences",grid_coverage,"grid outliers",np.sum(fixed_error.max(axis=1)>1),
      "grid max",fixed_error.max(axis=0),"grid mean",fixed_error.mean(axis=0))
print("replay",len(repair),sum(a!=b for _,_,_,a,b,_ in repair),
      sum(b<0 for _,_,_,_,b,_ in repair),max((r[-1] for r in repair),default=0))
(out/"coverage.json").write_text(json.dumps(repair,indent=2))

counts,xy,depth,grid_counts,grid_xy=zip(*clip_stats)
misses,valid,invalid,leaked,lost,above,clipped=np.sum(counts,axis=0)
print("mirror continuous mask differences, valid, invalid, leaked, lost, outliers, clipped",
      misses,valid,invalid,leaked,lost,above,clipped)
print("mirror continuous p99",np.percentile(np.concatenate(xy),99,axis=0),
      np.percentile(np.concatenate(depth),99))
mask_diff,validity_diff,kept=np.sum(grid_counts,axis=0)
worst=np.concatenate(grid_xy).max(axis=0)
print("mirror grid mask and validity differences, retained samples, max error",
      mask_diff,validity_diff,kept,worst)
assert misses<500 and valid>200000 and invalid>40000 and clipped>60000
assert leaked+lost<100 and above<150
assert np.percentile(np.concatenate(xy),99)<.55 and np.percentile(np.concatenate(depth),99)<.007
if strict:
    assert not any(grid_coverage) and fixed_error.max()<.55
    assert all(a!=b for _,_,_,a,b,_ in repair)
    assert mask_diff==validity_diff==0 and worst.max()<1
