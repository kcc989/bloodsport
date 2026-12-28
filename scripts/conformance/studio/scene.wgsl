// A full-screen stage and a skinned triangle stream share one draw.
// The model storage starts with indices. Each pose follows at a fixed stride.
struct Frame { root:vec4f, lamp:vec4f, flux:vec4f }
@group(0) @binding(0) var<storage,read> model:array<u32>;
@group(0) @binding(1) var<uniform> frame:Frame;
struct Point { @builtin(position) clip:vec4f, @location(0) world:vec3f, @location(1) albedo:vec3f }

@vertex fn vs(@builtin(vertex_index) i:u32)->Point {
    if i<3u {
        let p=array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i];
        return Point(vec4f(p,.99,1),vec3f(p,0),vec3f(0));
    }
    let at=12444u+(u32(frame.root.z)*3716u+model[i-3u])*4u;
    let raw=bitcast<vec3f>(vec3u(model[at],model[at+1u],model[at+2u]));
    let axis=.56;
    let p=vec3f(.828*raw.x+axis*raw.z,raw.y,-axis*raw.x+.828*raw.z)+vec3f(frame.root.xy,0);
    let clip=vec4f(p.x*.39,(p.y-.19*p.z)*.585-.69,.5-(p.z+p.y*.19)*.22,1);
    let rgb=unpack4x8unorm(model[at+3u]).rgb;
    return Point(clip,p,rgb*rgb);
}

fn stage(pos:vec2f)->vec3f {
    let p=(pos-vec2f(384,256))/256.;
    let sun=length(p-vec2f(.82,-.50));
    let gold=vec3f(1.,.36,.09);
    var c=mix(vec3f(.025,.032,.125),vec3f(.81,.21,.13),smoothstep(-1.,.48,p.y));
    c+=gold*.07/(.12+sun*sun);
    if sun<.275 { c=vec3f(3.,1.52,.46); }
    let ridge=abs(fract(p.x*.66+.42)-.5);
    if p.y>-.12+ridge*.84+.035*sin(p.x*19.) { c=vec3f(.13,.064,.18); }
    if p.y>.04+abs(fract(p.x*.79+.02)-.5)*.75+.025*cos(p.x*23.) { c=vec3f(.042,.036,.10); }
    if p.y>.35 {
        c=vec3f(.025,.03,.073)+gold*max(0.,.13-abs(p.x-.82)*.18)*(.5+.5*sin(p.y*150.));
    }
    let plane=vec2f(p.x,(p.y-.705)*5.);
    let d=length(plane);
    if length(plane-vec2f(0,.27))<1.13 { c=vec3f(.012,.013,.037); }
    if d<1.13 {
        c=mix(vec3f(.045,.05,.12),vec3f(.17,.13,.23),.5+.45*plane.y);
        let edge=min(abs(d-1.02),abs(d-1.10));
        c=mix(c,vec3f(.24,1.26,1.12),1.-smoothstep(.003,.023,edge));
        let dist=length(plane-vec2f(frame.root.x*.585,0));
        c*=1.-.77*exp(-dist*dist*11.);
        c+=gold*frame.lamp.w*exp(-abs(dist-(1.-frame.lamp.w)*.72)*45.)*4.;
    }
    return c;
}

@fragment fn fs(v:Point)->@location(0) vec4f {
    let n=normalize(cross(dpdy(v.world),dpdx(v.world)));
    let dir=frame.lamp.xyz-v.world;
    let light=frame.flux.rgb*max(0.,dot(n,normalize(dir)))/(.35+dot(dir,dir));
    let key=max(0.,dot(n,normalize(vec3f(-.55,.86,.77))));
    let rim=pow(clamp(1.-abs(n.z),0.,1.),3.);
    var color=v.albedo*(vec3f(.48,.52,.78)+key*1.18+light)+vec3f(.9,.35,.13)*rim;
    if v.clip.z>.98 { color=stage(v.clip.xy); }
    return vec4f(color*frame.flux.w,1);
}
