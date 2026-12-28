"""Exercise the independent CLI inside the installed viewer workspace."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
from subprocess import run
import sys


def invoke(source,*options,code=0):
    result=run([sys.executable,"model.py",source,*options],capture_output=True,text=True)
    assert result.returncode==code,(result.stdout[-500:],result.stderr)
    return json.loads(result.stdout)


def test_groups(doc,source):
    # Add a second primitive with a distinct material, reusing the exact
    # RiggedSimple geometry. Check separation, not a combined render.
    d=deepcopy(doc)
    d["materials"].append(deepcopy(d["materials"][0]))
    d["materials"][-1]["pbrMetallicRoughness"]["baseColorFactor"]=[1.,0.,0.,1.]
    primitives=d["meshes"][0]["primitives"]
    primitives.append(primitives[0]|{"material":len(d["materials"])-1})
    binary=source[20+int.from_bytes(source[12:16],"little"):]
    body=json.dumps(d).encode()
    body+=b" "*(-len(body)%4)
    header=pack("<4sIII4s",b"glTF",2,20+len(body)+len(binary),len(body),b"JSON")
    Path("groups.glb").write_bytes(header+body+binary)
    report=invoke("groups.glb","--clip","0","--export","groups")
    a,b=report["parts"]
    assert a["material"]!=b["material"] and a["folder"]!=b["folder"]
    def material(p):
        return json.loads((Path("groups")/p["folder"]/"material.json").read_bytes())
    assert material(a)["base"]!=material(b)["base"]
    report=invoke("groups.glb","--clip","rest","--select","2:1","--export","subset")
    assert [p["status"] for p in report["parts"]]==["unselected","supported"]
    assert not (Path("subset")/a["folder"]).exists()


def export(name,doc,source,directory,nodes):
    path=name+".glb"
    listing=invoke(path)
    assert listing["status"]=="inventory" and listing["clips"][0]["id"]==0
    assert listing["source_sha256"]==sha256(source).hexdigest()
    assert invoke(path,"--clip","99999",code=2)["status"]=="error"
    args=["--clip","0","--export",directory]
    if name=="alien":
        rejected=invoke(path,*args,code=1)
        assert not directory.exists()
        assert [p["node"] for p in rejected["parts"] if p["status"]=="unsupported"]==[3,4,6,7]
        args+=["--white-limit",".008"]
    else:
        test_groups(doc,source)
        report=invoke("Knight.glb","--clip","48","--select","52:0",code=1)
        assert "linear filtering" in next(p["reason"] for p in report["parts"] if p["status"]=="unsupported")
    report=invoke(path,*args)
    assert report["status"]=="supported"
    assert invoke(path,*args,code=2)["status"]=="error"
    assert json.loads((directory/"report.json").read_bytes())==report
    assert [p["node"] for p in report["parts"]]==list(nodes)
    textures=report["parts"][0]["textures"]
    assert all(p["textures"]==textures for p in report["parts"])
    assert len(list((directory/"textures").glob("*.bmas")))==len(textures)
    print("CLI export",name,len(nodes),"parts",len(textures),"shared textures")
    return {p["node"]:p for p in report["parts"]}


def originals(doc,source):
    start=28+int.from_bytes(source[12:16],"little")
    result={}
    for image in doc.get("images",[]):
        view=doc["bufferViews"][image["bufferView"]]
        offset=start+view.get("byteOffset",0)
        data=source[offset:offset+view["byteLength"]]
        result[sha256(data).hexdigest()]=data
    return result
