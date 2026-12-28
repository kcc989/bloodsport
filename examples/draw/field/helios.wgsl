// Original astronomical plate. Camera rays use positive axial depth.
struct View {
    right:vec4f, up:vec4f, forward:vec4f, eye:vec4f,
    extent:vec2f, near_fade:f32, count:u32,
}
@group(0) @binding(0) var<uniform> view:View;
@group(0) @binding(1) var<uniform> lamp:vec4f;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
struct Pixel {
    @location(0) color:vec4f,
    @location(1) id:vec4f,
    @builtin(frag_depth) depth:f32,
}
fn hash(p:vec2f)->f32 {
    var n=u32(p.x+4096)*1597334677u+u32(p.y+4096)*3812015801u;
    n=(n^(n>>16u))*2246822519u;
    return f32(n^(n>>13u))/4294967296.;
}
fn stroke(d:f32,r:f32)->f32 {
    return saturate(.5+r-abs(d));
}
fn sky(p:vec2f)->vec3f {
    let r=length(p);
    let a=atan2(p.y,p.x);
    let brass=vec3f(.91,.42,.135);
    let tide=sin(a*3+r*.014)*24.;
    var c=vec3f(.002,.005,.019)+vec3f(.011,.055,.098)*exp(-abs(p.y-p.x*.33+tide)*.019);
    c+=vec3f(.07,.008,.045)*exp(-abs(p.y+p.x*.18+tide-91)*.024);
    for(var i=0;i<2;i++) {
        let u=(p+vec2f(513,307))/(9.+18.*f32(i));
        let cell=floor(u);
        let h=hash(cell);
        let d=(fract(u)-(.26+.48*vec2f(hash(cell+7),hash(cell.yx))))*(9.+18.*f32(i));
        if h>.68 {
            c+=vec3f(.46,.66,1.)*stroke(length(d),.45+.3*f32(i))*(.44+f32(i)*1.5);
            if h>.94 && i==1 { c+=brass*exp(-min(abs(d.x),abs(d.y))*4.-length(d)*.38)*2.; }
        }
    }
    // Engraved radial marks, orbital paths and latitude bands.
    let tick=abs(fract(a*28.64789)-.5);
    c+=brass*(stroke(r-163,.4)+stroke(r-172,.6))*.42;
    if r>163 && r<171 && tick<.085 { c+=brass*.67; }
    let q=vec2f(.94*p.x-.34*p.y,.34*p.x+.94*p.y);
    for(var k=0;k<3;k++) {
        let f=f32(k);
        let band=length(q*vec2f(1.,1.6+f*.53))-(124.+61.*f);
        c+=brass*stroke(band,.54)*(.46-.105*f);
    }
    c+=brass*(stroke(r-69,.65)+stroke(r-73,.24))*.82;
    c+=brass*.13*exp(-r*.017);
    return c;
}
@fragment fn fs(@builtin(position) position:vec4f)->Pixel {
    let ndc=(position.xy/view.extent-.5)*vec2f(2,-2);
    let ray=view.forward.xyz+view.right.xyz*ndc.x/view.right.w+view.up.xyz*ndc.y/view.up.w;
    let eye=view.eye.xyz;
    let sun=vec3f(0,-.14,4.65);
    let bodies=array<vec4f,4>(vec4f(sun,.49),vec4f(-1.22,.36,3.75,.47),
        vec4f(1.14,-.48,3.42,.38),vec4f(.76,1.03,4.15,.245));
    var color=sky(position.xy-vec2f(320,204));
    var z=view.eye.w-.01;
    var id=0u;
    for(var i=0u;i<4;i++) {
        let sphere=bodies[i];
        let rel=sphere.xyz-eye;
        let t=dot(ray,rel)/dot(ray,ray);
        let closest=rel-t*ray;
        let d=sphere.w*sphere.w-dot(closest,closest);
        if d<=0 { continue; }
        let hit=t-sqrt(d/dot(ray,ray));
        if hit<view.forward.w || hit>=z { continue; }
        z=hit;
        id=i;
        let p=eye+t*ray-(t-hit)*ray;
        let n=normalize(p-sphere.xyz);
        let v=normalize(-ray);
        let edge=pow(1-saturate(dot(n,v)),2.4);
        let u=n.y+.3*n.x+.04*sin(9*n.z+6*n.x);
        let swirls=.5+.5*sin(u*47.+sin(18*u)*2.+n.z*3.);
        if i==0 {
            color=vec3f(9.,2.3,.25)*(.45+.55*swirls)+vec3f(3,4,1)*edge;
            continue;
        }
        let tones=array<vec3f,3>(vec3f(.024,.36,.45),vec3f(.74,.134,.036),vec3f(.45,.28,.73));
        let base=mix(tones[i-1],vec3f(.84,.73,.43),smoothstep(.74,.83,swirls)*.34);
        let axis=sun-p;
        let l=normalize(axis);
        // Softened inverse-square point flux, as in Bloodshot's pointFlux.
        let flux=lamp.x*vec3f(5.8,3.6,1.9)/(.18+dot(axis,axis));
        let spec=pow(saturate(dot(n,normalize(l+v))),48.);
        let key=saturate(dot(n,normalize(vec3f(-.35,.8,-.5))));
        color=base*(vec3f(.018,.03,.061)+vec3f(.22,.37,.55)*key);
        color+=(base+spec*1.3)*flux*saturate(dot(n,l));
        color+=vec3f(.21,.51,.73)*edge*(.35+key);
    }
    // A tilted foreground ring hides a strip of body 2, including its ID.
    let center=bodies[2].xyz;
    let normal=normalize(vec3f(-.26,1.,-.29));
    let denom=dot(normal,ray);
    if abs(denom)>.001 {
        let t=dot(normal,center-eye)/denom;
        let r=length(eye+t*ray-center);
        if t>1. && t<z && ((r>.46 && r<.565) || (r>.58 && r<.61)) {
            z=t;
            id=0;
            color=vec3f(1.8,.78,.24)*(.68+.31*sin(r*287.));
        }
    }
    let depth=view.eye.w*(z-view.forward.w)/(z*(view.eye.w-view.forward.w));
    return Pixel(vec4f(color,1),vec4f(f32(id)/255.,0,0,1),depth);
}
