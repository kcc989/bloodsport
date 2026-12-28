// LitView and LitVertex in packages/gfx/lit.blood
struct Strip { a: vec4f, b: vec4f, color: vec4f }
struct View {
    right: vec4f, up: vec4f, forward: vec4f, eye: vec4f,
    sun: vec4f, focus: vec4f, draw: vec4u,
    directional: vec4f, point: vec4f, radiance: vec3f, count: u32,
    strips: array<Strip,64>,
}
struct Vertex { position: vec3f, rgb: u32 }
@group(0) @binding(0) var<uniform> view: View;
@group(0) @binding(1) var<storage,read> vertices: array<Vertex>;
@group(0) @binding(2) var shadow: texture_depth_2d;

@group(0) @binding(6) var atlas: texture_2d<f32>;

@group(0) @binding(7) var filtering: sampler;

fn light_clip(p: vec3f) -> vec4f {
    let sun = normalize(view.sun.xyz);
    let axis = select(vec3f(0,1,0),vec3f(0,0,1),abs(sun.y)>0.999);
    let right = normalize(cross(axis, sun));
    let up = cross(sun, right);
    let rel = (p - view.focus.xyz) / view.sun.w;
    return vec4f(dot(rel, right), dot(rel, up), 0.5 - dot(rel, sun)*0.5, 1);
}
// For translated poses the position buffer contains local poses, then
// one Placement per actor, then optional receivers. Receivers use a
// base vertex after both arrays and are already in world coordinates.
fn actor_vertex(i:u32,k:u32,actorIndex:u32) -> Vertex {
    if (view.focus.w == -1.0 && i < view.draw.x) {
        let actor = vertices[view.draw.x * view.draw.y + actorIndex];
        let local = vertices[actor.rgb * view.draw.x + i];
        return Vertex(local.position + actor.position, local.rgb);
    }
    return vertices[k * view.draw.x + i];
}
fn has_spot()->bool {
    return view.focus.w==7. || view.focus.w==7.5 || view.focus.w==8. || view.focus.w==11. || view.focus.w==12. || view.focus.w>=15.;
}
// Physical cone angle and outgoing axis follow the pointFlux packet.
fn spot_clip(p:vec3f)->vec4f {
    let lamp=view.strips[9u+u32(view.point.w)];
    let f=lamp.color.xyz;
    let pole=select(vec3f(0,1,0),vec3f(0,0,1),abs(f.y)>0.999);
    let right=normalize(cross(f,pole));
    let up=cross(right,f);
    let rel=p-lamp.a.xyz;
    let z=dot(f,rel);
    let planes=view.strips[25].a;
    let c=lamp.color.w;
    let scale=c*inverseSqrt(1.-c*c);
    return vec4f(dot(right,rel)*scale,dot(up,rel)*scale,
        (z-planes.x)*planes.y/(planes.y-planes.x),z);
}

@vertex fn caster(@builtin(vertex_index) i: u32, @builtin(instance_index) k: u32)
        -> @builtin(position) vec4f {
    if (has_spot() && k>=view.draw.y) {
        return spot_clip(vertices[(k-view.draw.y)*view.draw.x+i].position);
    }
    return light_clip(actor_vertex(i,k,k).position);
}
// Two 8-float arrays follow the rows or the spotlight projection.
fn alpha_test(slot:u32,alpha:f32) {
    let i=slot%4u;
    var gain=select(view.strips[8].a[i],view.strips[8].b[i],slot>=4u);
    var cutoff=select(view.strips[8].color[i],view.strips[9].a[i],slot>=4u);
    if (view.focus.w==7.5) {
        gain=select(view.strips[25].b[i],view.strips[25].color[i],slot>=4u);
        cutoff=select(view.strips[26].a[i],view.strips[26].b[i],slot>=4u);
    }
    if (gain*alpha<cutoff) { discard; }
}
struct MaskCaster {
    @builtin(position) clip:vec4f,
    @location(0) uv:vec2f,
    @location(1) @interpolate(flat) slot:u32,
}
@vertex fn mask_caster(@builtin(vertex_index) i:u32,@builtin(instance_index) instance:u32)->MaskCaster {
    let n=max(1u,view.draw.y);
    let v=vertices[(instance%n)*view.draw.x+i];
    let uv=vec2f(vec2u(v.rgb,v.rgb>>15u)&vec2u(32767u))/32767.;
    // Directional slots 0..7, spot slots 8..15. Each spans n instances.
    let draw=instance/n;
    if (draw>=8u) { return MaskCaster(spot_clip(v.position),uv,draw-8u); }
    return MaskCaster(light_clip(v.position),uv,draw);
}
@fragment fn mask_depth(in:MaskCaster) {
    var alpha=1.;
    if ((u32(view.strips[in.slot].b.w)&16u)==0u) {
        alpha=textureSampleLevel(atlas,filtering,in.uv,0.).a;
    }
    alpha_test(in.slot,alpha);
}
struct Surface {
    @builtin(position) clip: vec4f,
    @location(0) world: vec3f,
    @location(1) albedo: vec3f,
    @location(2) uv: vec2f,
    @location(4) normal: vec3f,
    @location(5) tangent: vec4f,
    @location(3) @interpolate(flat) textured: u32,
    @location(6) @interpolate(flat) slot: u32,
}
fn project(p: vec3f) -> vec4f {
    let v = p - view.eye.xyz;
    let z = dot(view.forward.xyz, v);
    let near = view.forward.w;
    let far = view.eye.w;
    return vec4f(dot(view.right.xyz, v) * view.right.w,
                     dot(view.up.xyz, v) * view.up.w,
                     (z-near) * far / (far-near), z);
}
@vertex fn surface(@builtin(vertex_index) i: u32, @builtin(instance_index) instance: u32) -> Surface {
    let count=max(1u,view.draw.y);
    let k=instance%count;
    let vertex = actor_vertex(i,k,instance);
    var normal = vec3f(0);
    if (view.focus.w == 1.0 && k*view.draw.x+i < view.draw.x*view.draw.y) {
        normal = vertices[arrayLength(&vertices)-1u-(k*view.draw.x+i)].position;
    }
    var tangent = vec4f(0);
    let index = k*view.draw.x+i;
    let activeCount = view.draw.x*view.draw.y;
    if (view.focus.w >= 2.0 && index < activeCount) {
        let at = arrayLength(&vertices)-2u*activeCount+2u*index;
        normal = vertices[at].position;
        tangent = vec4f(vertices[at+1u].position,bitcast<f32>(vertices[at+1u].rgb));
    }
    let clip = project(vertex.position);
    return Surface(clip, vertex.position, unpack4x8unorm(vertex.rgb).bgr,
                   vec2f(vec2u(vertex.rgb, vertex.rgb >> 15u) & vec2u(32767u)) / 32767.0,
                   normal, tangent, vertex.rgb >> 31u, select(8u, instance/count, i<view.draw.x && view.draw.y>0u));
}
fn visibility(p: vec3f) -> f32 { return shadow_pcf(p,0.0025); }
fn shadow_pcf(p:vec3f,bias:f32) -> f32 {
    return depth_filter(light_clip(p).xyz,bias,0);
}
fn spot_visibility(p:vec3f)->f32 {
    let q=spot_clip(p);
    let b=view.strips[25].a;
    if (q.w<=b.x+b.z || q.w>b.y) { return 1.; }
    let bias=b.x*b.y*b.z/((b.y-b.x)*q.w*(q.w-b.z));
    return depth_filter(q.xyz/q.w,bias,i32(textureDimensions(shadow).y));
}
fn depth_filter(q:vec3f,bias:f32,offset:i32)->f32 {
    if (view.draw.y == 0u || view.draw.z == 0u || any(abs(q.xy) >= vec2f(1.0 - 4.0 / f32(textureDimensions(shadow).y))) || q.z < 0.0 || q.z > 1.0) {
        return 1.0;
    }
    let uv = q.xy * vec2f(0.5, -0.5) + 0.5;
    let pixel = vec2i(uv * f32(textureDimensions(shadow).y))+vec2i(offset,0);
    var sum = 0.0;
    for (var y = -1; y <= 1; y++) {
        for (var x = -1; x <= 1; x++) {
            let closest = textureLoad(shadow, pixel + vec2i(x,y), 0);
            sum += select(0.0, 1.0, q.z - bias <= closest);
        }
    }
    return sum / 9.0;
}
override coverage: bool = false;
@fragment fn shade(in: Surface) -> @location(0) vec4f {
    if (coverage) { return vec4f(1.0/255.0); }
    var n = normalize(cross(dpdy(in.world), dpdx(in.world)));
    if (dot(in.normal,in.normal) > 0.0001) { n = normalize(in.normal); }
    let diffuse = max(dot(n,normalize(view.sun.xyz)), 0.0);
    let direct = diffuse * visibility(in.world + 0.012*n);
    var lit = vec3f(0.46 + 0.7 * direct);
    if (view.focus.w == 1.0) {
        let delta = view.point.xyz - in.world;
        let distance = max(length(delta),0.0001);
        let falloff = max(1.0-distance/max(view.point.w,0.0001),0.0);
        let local = max(dot(n,delta/distance),0.0)*falloff*falloff;
        lit = view.directional.rgb*direct + vec3f(view.directional.a) + view.radiance*local;
    }
    // Directional sheen follows the deformed tangent instead of a world axis.
    if (dot(in.tangent.xyz,in.tangent.xyz)>0.0001 && direct>0.0) {
        let h = normalize(normalize(view.sun.xyz)+normalize(view.eye.xyz-in.world));
        let axis = dot(h,normalize(in.tangent.xyz));
        lit += vec3f(0.52*direct*pow(max(dot(n,h),0.0),6.0)*exp(-32.0*axis*axis));
    }
    let fog = smoothstep(2.0, 6.3, length(in.world.xz));
    var color = in.albedo;
    if (in.textured != 0u) {
        color = textureSampleLevel(atlas, filtering, in.uv, 0.0).rgb;
    }
    return vec4f(mix(color * lit, vec3f(0.05, 0.085, 0.15), fog), 1);
}

// Immutable 48-byte bind rows and compacted affine palettes. One compute
// invocation per vertex, shared by camera and light indexed draws.
struct Bind {
    position: vec3f,
    joints: array<u32,4>,
    weights: array<f32,4>,
    rgb: u32,
}
struct Joint { x: vec4f, y: vec4f, z: vec4f }
@group(0) @binding(3) var<storage,read> rows: array<Bind>;
@group(0) @binding(4) var<storage,read> palette: array<Joint>;
@group(0) @binding(5) var<storage,read_write> skinned: array<Vertex>;

@compute @workgroup_size(64)
fn skin(@builtin(global_invocation_id) id: vec3u) {
    let i = id.x;
    if (i >= view.draw.x * view.draw.y) { return; }
    deform(i,vec3f(0),vec3f(0),vec4f(0));
}

// Target-major tightly packed XYZ offsets, instance-major signed weights.
// Only this entry point requires the two additional storage bindings.
@group(0) @binding(8) var<storage,read> offsets: array<f32>;
@group(0) @binding(9) var<storage,read> coefficients: array<f32>;
@compute @workgroup_size(64)
fn morph_skin(@builtin(global_invocation_id) id: vec3u) {
    let i = id.x;
    let stride = view.draw.x;
    if (i >= stride * view.draw.y) { return; }
    let frames = view.focus.w >= 2.0;
    let start = select(0u,7u*stride,frames);
    let step = select(3u,9u,frames);
    let targets = (arrayLength(&offsets)-start)/(step*stride);
    var n = vec3f(0);
    var tangent = vec3f(0);
    var hand = 0.0;
    if (frames) {
        let b=7u*(i%stride);
        n=offset3(b);
        tangent=offset3(b+3u);
        hand=offsets[b+6u];
    }
    var delta = vec3f(0);
    for (var t=0u; t<targets; t++) {
        let w = coefficients[(i/stride)*targets+t];
        let j = start+step*(t*stride+i%stride);
        delta += w*offset3(j);
        if (frames) {
            n += w*offset3(j+3u);
            tangent += w*offset3(j+6u);
        }
    }
    deform(i,delta,n,vec4f(tangent,hand));
}

fn offset3(j:u32) -> vec3f {
    return vec3f(offsets[j],offsets[j+1u],offsets[j+2u]);
}

// Mirror animation.skin_frames on the blended linear map. Zero W marks
// an unusable frame (singular skin or degenerate basis) for readback.
fn write_frame(i:u32,m:mat3x3f,n:vec3f,t:vec4f) {
    let at=arrayLength(&skinned)-2u*view.draw.x*view.draw.y+2u*i;
    skinned[at]=Vertex(vec3f(0),0u);
    skinned[at+1u]=Vertex(vec3f(0),0u);
    let cofactor = cross(m[1],m[2]);
    let det = dot(m[0],cofactor);
    if (!(abs(det)>0.0)) { return; }
    let v = (cofactor*n.x+cross(m[2],m[0])*n.y+cross(m[0],m[1])*n.z)/det;
    if (!(dot(v,v)>1e-18)) { return; }
    let normal=normalize(v);
    let axis=m*t.xyz;
    let projected=axis-normal*dot(normal,axis);
    if (!(dot(projected,projected)>1e-18)) { return; }
    let tangent=normalize(projected);
    if (!(dot(normal,normal)>=0.99 && dot(tangent,tangent)>=0.99)) { return; }
    skinned[at]=Vertex(normal,0u);
    skinned[at+1u]=Vertex(tangent,bitcast<u32>(sign(det)*t.w));
}

fn deform(i:u32,delta:vec3f,n:vec3f,t:vec4f) {
    let row = rows[i % view.draw.x];
    let base = (i / view.draw.x) * view.draw.w;
    let p = vec4f(row.position + delta, 1);
    var result = vec3f(0);
    let bindNormal = vec3f(vec3u(row.joints[0],row.joints[1],row.joints[2]) >> vec3u(16u))/32767.5-1.0;
    var normal = vec3f(0);
    var linear = mat3x3f();
    var total = 0.0;
    for (var j = 0u; j < 4u; j++) {
        let w = row.weights[j];
        if (w > 0.0) {
            let m = palette[base + (row.joints[j] & 65535u)];
            result += vec3f(dot(m.x,p), dot(m.y,p), dot(m.z,p)) * w;
            if (view.focus.w == 1.0) {
                normal += vec3f(dot(m.x.xyz,bindNormal),dot(m.y.xyz,bindNormal),dot(m.z.xyz,bindNormal))*w;
            }
            if (view.focus.w >= 2.0) {
                linear += transpose(mat3x3f(m.x.xyz,m.y.xyz,m.z.xyz))*w;
            }
            total += w;
        }
    }
    if (view.focus.w == 1.0) {
        skinned[arrayLength(&skinned)-1u-i] = Vertex(normal,0u);
    }
    if (view.focus.w >= 2.0) { write_frame(i,linear,n,t); }
    skinned[i] = Vertex(result / total, row.rgb);
}

struct Sprite {
    @builtin(position) clip: vec4f,
    @location(0) coord: vec2f,
    @location(1) color: vec4f,
}
@vertex fn streak(@builtin(vertex_index) i: u32, @builtin(instance_index) k: u32) -> Sprite {
    let s = view.strips[k];
    let corner = array<vec2f,6>(vec2f(-1,-1),vec2f(1,-1),vec2f(1,1),
                                vec2f(-1,-1),vec2f(1,1),vec2f(-1,1))[i];
    let d = s.b.xyz-s.a.xyz;
    let edge = select(s.a,s.b,corner.x>0.0);
    let side = cross(d,view.forward.xyz);
    if (dot(side,side)<1e-10) {
        let shift = view.right.xyz*corner.x + view.up.xyz*corner.y;
        return Sprite(project(edge.xyz+shift*edge.w),corner,s.color);
    }
    return Sprite(project(edge.xyz+normalize(side)*corner.y*edge.w),vec2f(0,corner.y),s.color);
}
@fragment fn glow(in: Sprite) -> @location(0) vec4f {
    let alpha = in.color.a*(1.0-smoothstep(0.12,1.0,length(in.coord)));
    return vec4f(in.color.rgb*alpha,alpha);
}

// Opaque material pass. The same 48-byte rows as strips are interpreted as
// [base tint, metal], [roughness, normal scale, repeat, style], [emission, end].
@group(0) @binding(10) var detail: texture_2d<f32>;

// Bloodshot 9cd73ba, src/linux/trace/gpu/closure.wgsl.inc (MIT).
fn smith(v:vec3f,a:vec2f)->f32 {
    return 2.*v.z/max(1.e-7,v.z+length(vec3f(v.xy*a,v.z)));
}
fn masking(cosine:f32,alpha:f32)->f32 {
    return smith(vec3f(sqrt(saturate(1.-cosine*cosine)),0,cosine),vec2f(alpha));
}
// Isotropic specialization of the same GGX distribution, single scattering.
fn reflectance(base:vec3f,n:vec3f,l:vec3f,v:vec3f,metal:f32,rough:f32)->vec3f {
    let nl=saturate(dot(n,l));
    let nv=saturate(dot(n,v));
    if (nl*nv<=0.) { return vec3f(0); }
    let h=normalize(l+v);
    let nh=saturate(dot(n,h));
    let alpha=max(0.0025,rough*rough);
    let d=nh*nh*(alpha*alpha-1.)+1.;
    let distribution=alpha*alpha/(3.14159265*d*d);
    let f0=mix(vec3f(0.04),saturate(base),metal);
    let f=mix(f0,vec3f(1),pow(1.-saturate(dot(h,v)),5.));
    let spec=f*distribution*masking(nl,alpha)*masking(nv,alpha)/max(1e-7,4.*nl*nv);
    return nl*(spec+(1.-f)*(1.-metal)*base/3.14159265);
}
// bm_to_srgb from Bloodshot src/shading/stamps/shader_registry.blood.
fn encode_color(c:vec3f)->vec3f {
    return select(1.055*pow(c,vec3f(1.0/2.4))-0.055,12.92*c,c<=vec3f(0.0031308));
}
@group(0) @binding(11) var metallicRoughness: texture_2d<f32>;
@group(0) @binding(12) var emissive: texture_2d<f32>;

// Bloodshot src/linux/trace/gpu/air.wgsl.inc analyticFog, specialized
// to one eye-to-surface segment with constant linear in-scattering.
fn height_opacity(p:vec3f,profile:vec4f,maxOp:f32)->f32 {
    let origin=view.eye.xyz;
    let ray=p-origin;
    let tHit=length(ray);
    let density=profile.x;
    let falloff=profile.y;
    let baseY=profile.z;
    let t0=profile.w;
    if (density<=0. || maxOp<=0. || tHit<=t0) { return 0.; }
    let dir=ray/tHit;
    let len=tHit-t0;
    var tau=density*len;
    if(falloff>0.) {
        let u0=-falloff*(origin.y+t0*dir.y-baseY);
        let u1=-falloff*(origin.y+tHit*dir.y-baseY);
        let um=max(u0,u1);
        if(um<-80.) {return 0.;}
        let du=abs(u0-u1);
        let phi=select((1.-exp(-min(du,80.)))/max(du,1.e-4),1.-.5*du+du*du*(1./6.),du<1.e-4);
        if (um>80.) { return maxOp; }
        tau=min(density*len,1.e30)*phi;
        // Saturate opaque segments before an exponential can overflow.
        if (um>0. && tau>80.*exp(-um)) { return maxOp; }
        tau*=exp(um);
    }
    let raw=select(1.-exp(-max(0.,tau)),1.,tau>80.);
    return min(maxOp,raw);
}

// Bloodshot light.wgsl.inc pointFlux without IES. The application
// supplies a normalized outgoing axis, half-angle cosines and softening².
fn point_flux(row:Strip,outgoing:vec3f,d2:f32)->vec3f {
    var cone=1.;
    if (row.color.w>=0.) {
        cone=smoothstep(row.color.w,row.b.w,dot(outgoing,row.color.xyz));
    }
    return row.b.xyz*(cone/(row.a.w+d2));
}

fn material_direct(base:vec3f,n:vec3f,l:vec3f,eye:vec3f,metal:f32,rough:f32,bands:f32)->vec3f {
    if (bands>=2.) {
        let value=round(saturate(dot(n,l))*(bands-1.))/(bands-1.);
        return base*value/3.14159265;
    }
    return reflectance(base,n,l,eye,metal,rough);
}

// Linear material output before local lights, fog, exposure and encoding.
// Separate passes may blend this radiance before display conversion.
fn paint_linear(base:vec3f,n:vec3f,l:vec3f,eye:vec3f,metal:f32,rough:f32,bands:f32,
                visibilityFactor:f32,sun:vec3f,ambient:vec3f,occlusion:f32,emission:vec3f)->vec3f {
    let direct=material_direct(base,n,l,eye,metal,rough,bands);
    return direct*visibilityFactor*sun+ambient*base*occlusion+emission;
}

struct PaintState {
    base:vec3f, n:vec3f, eye:vec3f,
    metal:f32, rough:f32, bands:f32, radiance:vec3f, spot:f32,
}
fn incident(s:PaintState,world:vec3f,lamp:Strip,mask:f32)->vec3f {
    let to=lamp.a.xyz-world;
    let d2=dot(to,to);
    if (d2<=1.e-12 || dot(to,s.n)<=0.) { return vec3f(0); }
    let dir=to*inverseSqrt(d2);
    return material_direct(s.base,s.n,dir,s.eye,s.metal,s.rough,s.bands)*point_flux(lamp,-dir,d2)*mask;
}
fn paint_base(in:Surface)->PaintState {
    let l=normalize(view.sun.xyz);
    var n=normalize(cross(dpdy(in.world),dpdx(in.world)));
    if (dot(in.normal,in.normal)>1e-5) { n=normalize(in.normal); }
    let slope=1.-abs(dot(l,n));
    let texel=1./f32(textureDimensions(shadow).y);
    let visibilityFactor=shadow_pcf(in.world,texel*(view.point.x+view.point.y*slope));
    var base=vec3f(0.085,0.14,0.22);
    var metal=0.;
    var rough=0.8;
    var bands=0.;
    var emission=vec3f(0);
    var occlusion=1.;
    if (in.slot<view.count) {
        let row=view.strips[in.slot];
        let style=u32(row.b.w);
        bands=f32(style & 15u);
        base=row.a.rgb;
        var texelColor=vec4f(1.);
        if ((style & 16u)==0u) { texelColor=textureSampleLevel(atlas,filtering,in.uv,0.); }
        if (view.focus.w==3.5 || view.focus.w==7.5) { alpha_test(in.slot,texelColor.a); }
        base*=texelColor.rgb;
        metal=row.a.w;
        rough=row.b.x;
        let strength=f32(style >> 8u)/255.;
        if ((style & 32u)==0u || strength>0.) {
            let orm=textureSampleLevel(metallicRoughness,filtering,in.uv,0.).rgb;
            if ((style & 32u)==0u) {
                metal*=orm.b;
                rough*=orm.g;
            }
            occlusion=mix(1.,orm.r,strength);
        }
        emission=row.color.rgb;
        if ((style & 64u)==0u) { emission*=textureSampleLevel(emissive,filtering,in.uv,0.).rgb; }
        let axis=in.tangent.xyz-n*dot(n,in.tangent.xyz);
        if (row.b.y>0. && dot(axis,axis)>1e-6 && abs(in.tangent.w)>0.001) {
            let t=normalize(axis);
            let b=cross(n,t)*sign(in.tangent.w);
            let map=textureSampleLevel(detail,filtering,fract(in.uv*row.b.z),0.).xyz*2.-1.;
            n=normalize(n*max(0.001,map.z)+row.b.y*(map.x*t+map.y*b));
        }
    }
    let eye=normalize(view.eye.xyz-in.world);
    let radiance=paint_linear(base,n,l,eye,metal,rough,bands,visibilityFactor,
                              view.directional.rgb,view.radiance,occlusion,emission);
    var spot=1.;
    if (has_spot()) { spot=spot_visibility(in.world); }
    var state=PaintState(base,n,eye,metal,rough,bands,radiance,spot);
    if (view.focus.w>=5.) {
        var start=9u;
        var lampCount=u32(view.point.z);
        if (view.focus.w>=13.) {
            lampCount=min(lampCount,16u);
        } else if (view.focus.w>=9.) {
            let lists=vec4u(view.strips[25].b);
            let bit=1u<<in.slot;
            if ((lists.x&bit)!=0u) { start=26u; lampCount=lists.y; }
            if ((lists.z&bit)!=0u) { start=42u; lampCount=lists.w; }
        }
        for (var i=0u;i<lampCount;i++) {
            let lamp=view.strips[start+i];
            state.radiance+=incident(state,in.world,lamp,select(1.,spot,i==u32(view.point.w)));
        }
    }
    return state;
}

fn paint_output(in:Surface,state:PaintState)->vec4f {
    if (has_spot() && view.strips[25].a.w==1.) { return vec4f(vec3f(state.spot),1); }
    let radiance=state.radiance;
    if (view.focus.w>=4. && (u32(view.focus.w)&1u)==0u) {
        let fog=view.strips[8];
        let alpha=height_opacity(in.world,fog.a,fog.b.w);
        let scene=mix(radiance,fog.b.rgb,alpha);
        let exposed=max(vec3f(0),scene*view.directional.w);
        return vec4f(encode_color(exposed/(1.+exposed)),1);
    }
    let x=max(vec3f(0),radiance*view.directional.w);
    // Linear equivalent of the existing sRGB clear color.
    let haze=vec3f(0.003936,0.007851,0.019607);
    let rgb=mix(x/(1.+x),haze,smoothstep(2.,6.3,length(in.world.xz)));
    return vec4f(encode_color(rgb),1);
}

@fragment fn paint(in:Surface)->@location(0) vec4f {
    return paint_output(in,paint_base(in));
}

// Only this entry point statically uses binding 13. The initial 16 rows
// include the optional shadowed cone, promoted to the first row by Blood.
@group(0) @binding(13) var<uniform> additional:array<Strip,240>;
@fragment fn paint_full(in:Surface)->@location(0) vec4f {
    var state=paint_base(in);
    if (view.focus.w>=13.) {
        for (var i=16u;i<u32(view.point.z);i++) {
            state.radiance+=incident(state,in.world,additional[i-16u],1.);
        }
    }
    return paint_output(in,state);
}
