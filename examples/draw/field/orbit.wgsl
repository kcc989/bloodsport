// Eclipse over an inlet. All values are scene-linear, including the reflection.
@group(0) @binding(0) var<uniform> mode:vec4u;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
fn hash(q:vec2f) -> f32 {
    var n=u32(i32(q.x))*1664525u+u32(i32(q.y))*1013904223u;
    n=(n^(n>>16u))*2246822519u;
    return f32(n^(n>>13u))/4294967296;
}
fn noise(p:vec2f) -> f32 {
    let q=floor(p);
    let a=smoothstep(vec2f(0),vec2f(1),fract(p));
    return mix(mix(hash(q),hash(q+vec2f(1,0)),a.x),mix(hash(q+vec2f(0,1)),hash(q+1),a.x),a.y);
}
fn sky(p:vec2f) -> vec3f {
    let q=p-vec2f(0,106);
    let r=length(q);
    let d=r-71;
    let a=q/max(r,.01);
    let warm=vec3f(1,.29,.066);
    let cold=vec3f(.085,.35,.72);
    let haze=exp(-abs(p.y)*.016);
    var c=mix(vec3f(.003,.006,.022),vec3f(.5,.084,.04),haze)*exp(-abs(p.x)*.004);
    let vapor=noise(p*vec2f(.008,.064))+.4*noise(p*vec2f(.03,.18));
    c+=cold*vapor*.034+warm*haze*vapor*.31;
    let star=floor(p/8);
    let point=fract(p/8)*8-vec2f(hash(star+31),hash(star-21))*6-1;
    c+=cold*max(0,1-length(point))*max(0,hash(star)-.88)*9;
    let stream=noise(a*34)*.6+.4*noise(a*148);
    c+=warm*exp(-abs(d)*.051)*(.09+stream*.24);
    let sun=1-smoothstep(-1,1,d-1.7+1.7*a.y-stream);
    let moon=1-smoothstep(-1,1,d);
    c=mix(c,vec3f(12,3.2,.5)*(1+stream),sun);
    c=mix(c,vec3f(.002,.002,.009)+.012*warm*pow(max(r/71,0),6),moon);
    let jewel=length(q-vec2f(40,-59));
    c+=vec3f(39,24,8)*exp(-jewel*.6);
    // Successive folded headlands recede toward the horizon.
    for (var i=0;i<4;i++) {
        let t=f32(i);
        let x=p.x+53*t;
        let ridge=abs(p.x)*(.49-.069*t)*(.36+.6*noise(vec2f(x*.016,t))+.2*noise(vec2f(x*.05,t)));
        let height=ridge+4*noise(vec2f(x*.17,t))+6-4*t;
        let rock=mix(vec3f(.093,.026,.048),vec3f(.001,.003,.012),sqrt(t/3));
        c=mix(c,rock*(.45+.8*vapor),1-smoothstep(height-.65,height+.65,p.y));
    }
    return c;
}
@fragment fn fs(@builtin(position) v:vec4f) -> @location(0) vec4f {
    let xy=vec2u(v.xy);
    if mode.x!=0u {
        var c=vec3f(.125,.25,.5);
        if xy.x<160u { c=vec3f(1,.5,.25); }
        if all(xy==vec2u(320,180)) { c=vec3f(48,8,2); }
        if all(xy==vec2u(640,360)) { c=vec3f(0,4,32); }
        return vec4f(c,1);
    }
    let p=vec2f(v.x-320.5,226.5-v.y);
    if p.y>=0 { return vec4f(sky(p),1); }
    let k=-p.y/135;
    let u=p*vec2f(.043,.83)/(k+.54);
    let wave=noise(u)+.5*noise(u*1.83)-.75;
    let mirror=vec2f(p.x+wave*(12+60*k),-p.y*1.26+wave*(8+72*k));
    let wet=sky(mirror)*vec3f(.37,.39,.55)*(.94-.68*k);
    return vec4f(wet+vec3f(.001,.014,.033)*(.7+wave),1);
}
