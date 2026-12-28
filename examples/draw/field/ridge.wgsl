@group(0) @binding(0) var<uniform> mode:vec4u;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
struct Pixel {
    @location(0) color:vec4f,
    @builtin(frag_depth) depth:f32,
}
fn hash(ij:vec2f) -> f32 {
    var n=u32(ij.x+128.)*1597334677u+u32(ij.y+128.)*3812015801u;
    n=(n^(n>>16u))*2246822519u;
    return f32(n^(n>>13u))/4294967296.;
}
@fragment fn fs(@builtin(position) pos:vec4f) -> Pixel {
    let p=pos.xy;
    let x=p.x;
    let y=p.y;
    let m=mode.x;
    if m>=2 && m<=5 {
        let z=3.5+x/320;
        var depth=select((z-1)/8,9*(z-1)/(8*z),m==3 || m==5);
        if m>=4 { depth=1-depth; }
        return Pixel(vec4f(0,0,0,1),depth);
    }
    let uv=p/vec2f(640,384);
    let moon=p-vec2f(438,87);
    let r=length(moon);
    var sky=mix(vec3f(.009,.007,.046),vec3f(.5,.13,.24),pow(uv.y,1.4));
    sky+=vec3f(.09,.24,.24)*exp(-r*.011);
    let tile=floor(p/18);
    let speck=hash(tile);
    let star=length(fract(p/18)-vec2f(speck,hash(tile.yx)));
    if speck>.77 && star<.04 { sky+=vec3f(.68,.87,1.); }
    if r<41 { sky=vec3f(.78,1,.94); }
    if abs(r-48)<.7 || abs(r-66)<.5 { sky+=vec3f(.12,.32,.31); }
    var z=8.;
    var c=sky;
    // Staggered basalt banks with sloped faces crossing the particle depth.
    for(var i=0;i<3;i++) {
        let k=f32(i);
        let w=24.+6*k;
        let t=(x+9*k)/w;
        let f=fract(t);
        let h=hash(vec2f(floor(t),k+22));
        let wave=abs(x-320.)*.31;
        let lip=270.+44*k-wave-68*h+10*abs(f-.45);
        if y>lip {
            z=5.8-1.03*k+.003*(lip-y);
            let front=mix(vec3f(.086,.05,.16),vec3f(.006,.004,.029),k*.5);
            c=front*select(.72,1.22,f>.48);
            if y<lip+9 { c+=vec3f(.081,.12,.18)*(1.-.3*k); }
            if y<lip+1.6 { c+=vec3f(.14,.26,.32); }
            if f<.04 { c*=.42; }
        }
    }
    if y>313 {
        let ripple=hash(vec2f(floor(x/21),floor(y/2)));
        let glow=exp(-abs(x-320.+(ripple-.5)*112.)*.011);
        c=vec3f(.01,.012,.051)+vec3f(.76,.14,.09)*glow*ripple*(384-y)/71;
        z=3.7-(y-313)*.012;
    }
    return Pixel(vec4f(c,1),(z-1)/8);
}
