"""Independent CPU projection, filtering and direct-light BRDF oracle for the fixture."""
import numpy as np


def unit(v):
    return v/np.linalg.norm(v,axis=-1,keepdims=True)


def dot(a,b):
    return (a*b).sum(axis=-1,keepdims=True).clip(0,1)


def sample(image,uv,srgb=False):
    x,y = (uv*2048-.5).T
    out = np.zeros((len(x),3))
    for i in (np.floor(x),np.floor(x)+1):
        for j in (np.floor(y),np.floor(y)+1):
            texel = image[j.astype(int)%2048,i.astype(int)%2048,:3]/255
            if srgb:
                texel = np.where(texel<=.04045,texel/12.92,((texel+.055)/1.055)**2.4)
            out += texel*((1-abs(i-x))*(1-abs(j-y)))[:,None]
    return out


def shade(material,maps,uv,p,n,t,back):
    pbr = material["pbrMetallicRoughness"]
    detail = material["normalTexture"]
    repeat = detail.get("extensions",{}).get("KHR_texture_transform",{}).get("scale",[1,1])
    color = sample(maps[0],uv,True)
    base = color*pbr.get("baseColorFactor",[1]*4)[:3]
    emissive = np.array(material.get("emissiveFactor",[0]*3))*(color if "emissiveTexture" in material else 1)
    emissive *= material.get("extensions",{}).get("KHR_materials_emissive_strength",{}).get("emissiveStrength",1)
    orm = sample(maps[2],uv)
    metal = orm[:,2:3]*pbr.get("metallicFactor",1)
    rough = orm[:,1:2]*pbr.get("roughnessFactor",1)
    normal = sample(maps[1],uv*repeat)*2-1
    axis = unit(t[:,:3]-n*(n*t[:,:3]).sum(axis=1,keepdims=True))
    bitangent = np.cross(n,axis)*np.sign(t[:,3:])
    n = unit(n*normal[:,2:].clip(.001)+detail.get("scale",1)*(normal[:,:1]*axis+normal[:,1:2]*bitangent))
    # Reverse the final mapped normal independently of the cooked back frame.
    n[back] *= -1
    light = unit(np.array([.35,.55,1]))
    view = unit([0,-.125,3]-p)
    half = unit(view+light)
    nl,nv,nh = dot(n,light),dot(n,view),dot(n,half)
    a2 = np.maximum(.0025,rough**2)**2
    density = a2/(np.pi*(1-(1-a2)*nh**2)**2)
    f0 = .04*(1-metal)+metal*base
    fresnel = f0+(1-f0)*(1-dot(half,view))**5

    def visibility(x):
        return 1/(x+np.sqrt(a2+(1-a2)*x**2))

    spec = fresnel*density*visibility(nl)*visibility(nv)
    direct = np.where(nv>0,nl*(spec+(1-fresnel)*(1-metal)*base/np.pi),0)
    def display(value):
        mapped = value/(1+value)
        return np.rint(255*np.where(mapped<=.0031308,12.92*mapped,1.055*mapped**(1/2.4)-.055))

    # Compare with full-precision glTF strength before packet quantization.
    lit = [3,2.8,2.6]*direct+emissive
    ambient = [.14,.16,.18]*base
    strength = material["occlusionTexture"].get("strength",1)
    transform = material["occlusionTexture"].get("extensions",{}).get("KHR_texture_transform",{})
    ao_uv = uv*transform.get("scale",[1,1])+transform.get("offset",[0,0])
    attenuation = 1+strength*(sample(maps[2],ao_uv)[:,:1]-1)
    return display(lit+ambient),display(lit+ambient*attenuation)


def verify(scene,data,frames,maps,image):
    # Use original accessor bytes and independent per-pixel perspective interpolation.
    # Tangents are the cooked input, separately compared with MikkTSpace by --tangent.
    index = np.frombuffer(data,"<u2",23322,127456).reshape(-1,3)
    point = np.frombuffer(data,"<f4",3983*3,47796).reshape(-1,3).astype(float)[index]
    uv = np.frombuffer(data,"<f4",3983*2,95592).reshape(-1,2).astype(float)[index]
    uv = np.rint(uv*32767)/32767
    normal = unit(np.frombuffer(data,"<f4",3983*3,0).reshape(-1,3).astype(float)[index])
    offset = 0
    tangents, double = [], []
    for part in scene["meshes"][0]["primitives"]:
        count = scene["accessors"][part["indices"]]["count"]
        both = scene["materials"][part["material"]].get("doubleSided",False)
        front = frames[offset:offset+count*7].reshape(-1,3,7)
        if both:
            reverse = frames[offset+count*7:offset+count*14].reshape(-1,3,7)
            assert np.array_equal(reverse,-front[:,[0,2,1]])
        tangents.append(front[:,:,3:])
        double.extend([both]*(count//3))
        offset += count*(14 if both else 7)
    tangent = np.concatenate(tangents).astype(float)
    z = 3-point[:,:,2]
    screen = (point[:,:,:2]+[0,.125])*[2.45,-2.45]/z[:,:,None]*192+192
    tri = np.concatenate([screen,np.ones((*screen.shape[:2],1))],axis=2)
    back = np.linalg.det(tri)>0  # screen Y points down
    visible = ~back | np.array(double)
    inv = np.linalg.pinv(tri)
    # Ignore points within 1/16 pixel of a visible raster boundary.
    margin = .0625*np.linalg.norm(inv[:,:2,:],axis=1)
    best = []
    rejected = 0
    # Only narrow strips of the single-sided range face the rear camera.
    step = 17 if all(double) else 4
    for y in range(13,384,step):
        for x in range(11,384,step):
            b = np.array([x+.5,y+.5,1])@inv
            hit = np.flatnonzero(b.min(axis=1)>=0)
            if not len(hit):
                continue
            hit = hit[visible[hit]]
            if not len(hit):
                if np.any(visible & ((b+margin).min(axis=1)>=0)):
                    continue
                assert np.array_equal(image[y,x],image[0,0]), (x,y,image[y,x],image[0,0])
                rejected += 1
                continue
            depths = (b[hit]/z[hit]).sum(axis=1)
            k = hit[depths.argmax()]
            if min(b[k])>.04:
                best.append((x,y,k,b[k]/z[k]/depths.max()))
    x,y,k,w = [np.array(a) for a in zip(*best)]

    def interp(a):
        return (a[k]*w[:,:,None]).sum(axis=1)

    args = [interp(uv),interp(point),unit(interp(normal)),interp(tangent),back[k]]
    print("CPU visible rear probes / culled",back[k].sum(),rejected)
    if not all(double):
        assert rejected>1500 and back[k].sum()>900
    end = 0
    for part in scene["meshes"][0]["primitives"]:
        start,end = end,end+scene["accessors"][part["indices"]]["count"]//3
        mask = (k>=start)&(k<end)
        if not scene["materials"][part["material"]].get("doubleSided",False):
            assert not back[k[mask]].any()
        assert mask.sum()>=40
        expected,occluded = shade(scene["materials"][part["material"]],maps,*(a[mask] for a in args))
        difference = expected-occluded
        assert difference.min()>=0
        # The single-sided rear slivers can contain only neutral AO.
        if scene["materials"][part["material"]].get("doubleSided",False):
            assert difference.max()>0
        print("CPU AO contrast changed channels / peak",np.count_nonzero(difference),difference.max())
        err = abs(image[y[mask],x[mask],:3]-occluded)
        print("material",part["material"],"CPU interior probes",len(err),"mean/max byte error",err.mean(),err.max())
        assert err.max()<=4 and err.mean()<.5
