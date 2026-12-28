"""Checks specific to the pinned Babylon.js Alien GLB. See ../README.md."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
from subprocess import run

import numpy as np


def check_rejections(source,doc):
    # Exercise strict selection and sampler checks without changing any
    # geometry, embedded images or animation bytes.
    binary=source[20+int.from_bytes(source[12:16],"little"):]
    def rejected(d,node,reason):
        body=json.dumps(d,separators=(",",":")).encode()
        body+=b" "*(-len(body)%4)
        header=pack("<4sIII4s",b"glTF",2,20+len(body)+len(binary),len(body),b"JSON")
        Path("source.glb").write_bytes(header+body+binary)
        request=dict(node=node,part=0,clip=0,channels=True,budget=16777216)
        Path("request.json").write_text(json.dumps(request))
        result=run(["./cook"],capture_output=True,text=True)
        assert result.returncode and reason in result.stdout,result

    rejected(doc,0,"unsupported animation target")
    bad=deepcopy(doc)
    bad["animations"][0]["channels"][0]["sampler"]=999
    rejected(bad,5,"invalid sibling weights target")
    bad=deepcopy(doc)
    bad["animations"][0]["samplers"][0]["output"]=999
    rejected(bad,5,"invalid sibling weights references")
    bad=deepcopy(doc)
    bad["materials"][0]["normalTexture"]["texCoord"]=1
    rejected(bad,5,"Import rejected")
    for settings,reason in [({"minFilter":9987},"linear filtering"),
                            ({"magFilter":9728},"linear filtering"),
                            ({"wrapT":33071},"repeat and identity")]:
        bad=deepcopy(doc)
        bad["samplers"]=[settings]
        bad["textures"][2]["sampler"]=0
        rejected(bad,5,reason)


def verify_images(source,doc,material):
    start=28+int.from_bytes(source[12:16],"little")
    slots={m["slot"]:m for m in material["maps"]}
    assert set(slots)=={"orm","normal"}
    for desc,image in zip([material,slots["orm"],slots["normal"]],doc["images"],strict=True):
        view=doc["bufferViews"][image["bufferView"]]
        offset=start+view.get("byteOffset",0)
        assert desc["image_bytes"]==view["byteLength"]
        assert sha256(source[offset:offset+view["byteLength"]]).hexdigest()==desc["image_sha256"]


def verify_pose(source,doc,selection,prim,time,frame,material):
    # Independent float64 reference for the four skins and two head targets.
    start=28+int.from_bytes(source[12:16],"little")
    def read(index):
        a=doc["accessors"][index]
        view=doc["bufferViews"][a["bufferView"]]
        assert "byteStride" not in view
        dtype={5126:"<f4",5121:"u1"}[a["componentType"]]
        width={"MAT4":16,"VEC4":4,"VEC3":3,"VEC2":2,"SCALAR":1}[a["type"]]
        return np.frombuffer(source,dtype,count=a["count"]*width,
                             offset=start+view.get("byteOffset",0)+a.get("byteOffset",0)).reshape(-1,width)

    animation=doc["animations"][0]
    rotations={}
    for channel in animation["channels"]:
        node=channel["target"]["node"]
        if node not in (9,10,14,15):
            continue
        sampler=animation["samplers"][channel["sampler"]]
        assert sampler["interpolation"]=="CUBICSPLINE" and channel["target"]["path"]=="rotation"
        times=read(sampler["input"]).astype(float).ravel()
        keys=read(sampler["output"]).astype(float).reshape(-1,3,4)
        i=np.searchsorted(times,time,side="right")-1
        dt=times[i+1]-times[i]
        u=(time-times[i])/dt
        rotations[node]=((1+2*u)*(1-u)**2*keys[i,1]+u*(1-u)**2*dt*keys[i,2]
                         +(3-2*u)*u**2*keys[i+1,1]+(u-1)*u**2*dt*keys[i+1,0])

    skin=doc["skins"][doc["nodes"][selection]["skin"]]
    inverse=read(skin["inverseBindMatrices"]).reshape(-1,4,4).transpose(0,2,1)
    world={}
    for index,parent in [(17,None),(16,17),(15,16),(14,15),(13,14),(9,13),(10,13)]:
        node=doc["nodes"][index]
        q=rotations.get(index,node.get("rotation",[0,0,0,1]))
        x,y,z,w=q/np.linalg.norm(q)
        cross=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
        local=np.eye(4)
        local[:3,:3]+=2*w*cross+2*cross@cross
        local[:3,3]=node.get("translation",[0,0,0])
        world[index]=local if parent is None else world[parent]@local
    joints=[world[index]@inverse[i] for i,index in enumerate(skin["joints"])]
    attr=prim["attributes"]
    matrices=np.array(joints)[read(attr["JOINTS_0"])]
    blended=np.einsum("nkij,nk->nij",matrices,read(attr["WEIGHTS_0"]))
    white_error=0 if "COLOR_0" not in attr else 1-read(attr["COLOR_0"]).min()
    assert abs(white_error-material["white_error"])<1e-7
    xyz=read(attr["POSITION"]).astype(float)
    normal=read(attr["NORMAL"]).astype(float)
    if selection==0:
        sampler=animation["samplers"][0]
        assert sampler.get("interpolation","LINEAR")=="LINEAR"
        t=read(sampler["input"]).ravel()
        weights=read(sampler["output"]).reshape(-1,2)
        amounts=[np.interp(time,t,column) for column in weights.T]
        print("facial weights",time,amounts)
        original=xyz.copy()
        for amount,target in zip(amounts,prim["targets"],strict=True):
            xyz+=amount*read(target["POSITION"])
            normal+=amount*read(target["NORMAL"])
        assert np.linalg.norm(xyz-original,axis=1).max()>.001
    expected_n=np.einsum("nji,nj->ni",np.linalg.inv(blended[:,:3,:3]),normal)
    expected_n/=np.linalg.norm(expected_n,axis=1)[:,None]
    normal_error=np.abs(expected_n-frame[:,3:6]).max()
    assert normal_error<2e-5,normal_error
    expected=np.einsum("nij,nj->ni",blended[:,:3,:3],xyz)+blended[:,:3,3]
    error=np.abs(expected-frame[:,:3]).max()
    print("Authored pose",len(xyz),time,error,normal_error)
    assert error<2e-5 and np.max(np.abs(read(attr["TEXCOORD_0"])-frame[:,6:]))<1e-6
