// Circular brass vanes at different world depths. Each pixel casts a ray
// whose parameter is positive axial depth in the particle camera.
struct View {
    right:vec4f, up:vec4f, forward:vec4f, eye:vec4f,
    extent:vec2f, near_fade:f32, count:u32,
}
@group(0) @binding(0) var<uniform> v:View;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
struct Pixel {
    @location(0) color:vec4f,
    @builtin(frag_depth) depth:f32,
}
fn seed(p:vec2f) -> f32 {
    var n=u32(p.x+4096)*1597334677u+u32(p.y+4096)*3812015801u;
    n=(n^(n>>16u))*2246822519u;
    return f32(n^(n>>13u))/4294967296.;
}
@fragment fn fs(@builtin(position) pos:vec4f) -> Pixel {
    let uv=(pos.xy/v.extent-.5)*vec2f(2,-2);
    let d=v.forward.xyz+v.right.xyz*(uv.x/v.right.w)+v.up.xyz*(uv.y/v.up.w);
    let eye=v.eye.xyz;
    let far=v.eye.w;
    let near=v.forward.w;
    var z=far-.01;
    let sky=d.xy/max(.1,d.z);
    let star=sky*28.;
    let rnd=seed(floor(star));
    let brass=vec3f(1,.49,.14);
    let ice=vec3f(.14,.78,.96);
    var c=vec3f(.004,.009,.039)+ice*(.2*exp(-length(sky)*3.5));
    c+=vec3f(.17,.03,.062)*exp(-abs(sky.y+.17)*6.);
    if rnd>.76 && length(fract(star)-vec2f(rnd,seed(floor(star.yx))))<.05 { c+=vec3f(.7,.92,1); }
    // Obsidian tiled floor with reflected pools of light.
    if d.y<0 {
        let t=-.70/d.y;
        if t>=near && t<z {
            let p=eye.xz+t*d.xz;
            let line=abs(fract(p*2)-.5);
            let glint=exp(-abs(p.x)*1.9-abs(p.y-4)*.9);
            c=vec3f(.009,.011,.037)+vec3f(.74,.18,.12)*glint;
            c+=ice*(.03+.19*glint)*select(.1,1.,max(line.x,line.y)>.48);
            z=t;
        }
    }
    for(var i=0;i<4;i++) {
        let k=f32(i);
        let layer=6.25-k*.91;
        if d.z<=.001 { continue; }
        let t=(layer-eye.z)/d.z;
        if t<near || t>=z { continue; }
        let p=eye.xy+t*d.xy;
        let r=length(p);
        let radius=2.78-.65*k;
        let edge=abs(r-radius);
        let a=atan2(p.y,p.x)+k*.83;
        let sector=abs(fract(a*1.9098593)-.5);
        let tick=abs(fract(a*15.278875)-.5);
        let gem=length(vec2f(edge,sector*radius*.52));
        let rim=abs(edge-.053);
        let mask=select(1.,.16,k>1. && p.y>-.23 && p.x<.42);
        c+=brass*.12*exp(-edge*23.)*mask;
        if mask<1. { continue; }
        if edge<.058 || gem<.087 || (edge<.095 && tick<.075) {
            let glint=pow(abs(p.x*.7+p.y*.714)/max(.01,r),12.);
            c=brass*(.06+glint*.32+select(0.,.61,rim<.008));
            if edge<.033 { c=mix(vec3f(.012,.02,.055),ice*.59,select(.0,1.,tick<.092)); }
            if gem<.078 { c=brass*select(.09,.88,gem>.065); }
            if gem<.042 { c=ice+vec3f(.31); }
            z=t;
        }
    }
    return Pixel(vec4f(c,1),far*(z-near)/(z*(far-near)));
}
