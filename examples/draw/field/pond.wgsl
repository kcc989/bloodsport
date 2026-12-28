// Ten depth-tested sprites. Color and packed RGB ID share the same discard.
@group(0) @binding(0) var<uniform> view:vec4u;
struct Point {
    @builtin(position) p:vec4f, @location(0) uv:vec2f,
    @location(1) @interpolate(flat) object:u32
}
struct Layer { @location(0) paint:vec4f, @location(1) id:vec4f }
@vertex fn vs(@builtin(vertex_index) i:u32,@builtin(instance_index) n:u32) -> Point {
    let corner=array<vec2f,6>(vec2f(-1,-1),vec2f(1,-1),vec2f(1,1),
        vec2f(-1,-1),vec2f(1,1),vec2f(-1,1))[i];
    let shift=f32(view.z);
    // Center, scale and bearing in the 640 by 384 design.
    let shapes=array<vec4f,10>(
        vec4f(76,60,.92,.62),vec4f(596,306,1.16,-2.72),vec4f(92,350,1.03,-.64),
        vec4f(564,9,.77,2.7),vec4f(29,155,.54,-.35),vec4f(164,98,.48,.97),
        vec4f(376,269,.93,2.73),vec4f(448,101,.76,-2.51),vec4f(258+98*shift,163+98*shift,1.16,-.32),
        vec4f(320,192,1,0));
    let shape=shapes[n];
    let c=cos(shape.w);
    let s=sin(shape.w);
    let span=select(select(vec2f(175,99),vec2f(86),n<6),vec2f(320,192),n==9);
    let local=corner*span;
    let pixel=shape.xy+shape.z*mat2x2f(c,s,-s,c)*local;
    return Point(vec4f(pixel/vec2f(320,-192)+vec2f(-1,1),f32(n+1)/16,1),local,n);
}
fn oval(p:vec2f,size:vec2f) -> f32 {
    let q=p/size;
    return dot(q,q);
}
fn koi(local:vec2f,n:u32) -> vec3f {
    let p=local-vec2f(0,13*sin(local.x*.019));
    let x=p.x;
    let y=abs(p.y);
    let body=oval(vec2f(x,y),vec2f(94,34+.113*x));
    let fin=oval(vec2f(x-32+.65*y,y-42),vec2f(16,26));
    let tail=oval(vec2f(x+121,y-14+.56*(x+121)),vec2f(40,14));
    let cream=vec3f(1,.89,.71);
    let vermilion=vec3f(.95,.071,.017);
    let carbon=vec3f(.016,.022,.033);
    let gold=vec3f(1,.47,.037);
    if body>1 {
        if min(fin,tail)>1 { discard; }
        let ribs=select(atan2(y,-x-80),atan2(y-19,26-x),fin<1);
        let rib=.8+.15*cos(47*ribs);
        return select(cream,gold,n==6)*rib*(1-.56*min(fin,tail));
    }
    let spots=sin(x*.103+y*.042)+.62*cos(p.y*.151-x*.068)+.26*sin(x*.22+p.y*.24);
    var color=select(cream,vermilion,spots>.23);
    if n==6 { color=select(gold,vermilion,spots>.92); }
    if n==7 { color=select(carbon,cream,spots>.2); }
    if x>48 { color=select(cream,gold,n==6); }
    if oval(vec2f(x-66,p.y+3),vec2f(14,16))<1 { color=vermilion; }
    if x<47 {
        let cell=vec2f(fract(x/9+.5*floor(p.y/9)),fract(p.y/9))-.5;
        let lip=smoothstep(.39,.52,length(cell))*smoothstep(.04,.36,-cell.x);
        color*=1-.23*lip;
    }
    color*=1-.57*body;
    color+=vec3f(.13,.10,.067)*exp(-.017*(p.y+8)*(p.y+8));
    if x<27 && x> -61 && y<3 { color=mix(color,cream,.46); }
    let eye=length(vec2f(x-74,y-17));
    if eye<4.7 { color=cream; }
    if eye<3.6 { color=carbon; }
    if length(vec2f(x-75,y-16))<1.1 { color=vec3f(1); }
    return color;
}
fn lily(p:vec2f,n:u32) -> vec3f {
    let a=atan2(p.y,p.x);
    let r=length(p);
    let border=71+2*cos(13*a)+1.5*sin(5*a);
    if r>border || abs(a)<.19 { discard; }
    let vein=pow(abs(cos(a*8+.005*r)),28);
    var color=mix(vec3f(.014,.134,.091),vec3f(.28,.59,.18),.28+.54*r/72-.19*sin(a));
    color+=vec3f(.09,.085,.025)*vein+.034*sin(r*.19+3*a);
    if border-r<2 { color*=.56; }
    if n<=1 {
        let q=p+vec2f(7,6);
        let b=atan2(q.y,q.x);
        for(var j=0;j<3;j++) {
            let v=f32(j);
            let petal=pow(abs(cos(b*4.5+1.5*v)),.6);
            let t=length(q)/((44-10*v)*(.44+.56*petal));
            if t<1 {
                color=mix(vec3f(.81,.087,.24),vec3f(1,.86,.79),t);
            }
        }
        if length(q)<8+cos(14*b) { color=vec3f(1,.59,.085); }
    }
    return color;
}
fn water(p:vec2f) -> vec3f {
    let q=p+15*vec2f(sin(p.y*.031),cos(p.x*.025));
    let wave=cos(q.x*.054)+cos(q.y*.066)+.25*sin(q.y*.164+q.x*.051);
    var color=mix(vec3f(.004,.025,.061),vec3f(.018,.244,.255),clamp(.69-length(p)/550+.078*wave,0,1));
    color+=vec3f(.016,.053,.043)*exp(-18*abs(wave));
    let ripple=length((p-vec2f(-174,62))*vec2f(1,1.23));
    if ripple<54 { color+=vec3f(.084,.25,.23)*pow(abs(cos(ripple*.182)),28); }
    let tile=floor(p/vec2f(113,97));
    let seed=fract(dot(tile,vec2f(.337,.793)));
    let offset=vec2f(.21,.33)+vec2f(.41,.47)*vec2f(seed,fract(seed*7));
    let cell=(fract(p/vec2f(113,97))-offset)*vec2f(113,97);
    let ring=abs(length(cell)-1.1-3*seed);
    color+=vec3f(.12,.24,.25)*max(0.,1.-ring)*seed*seed;
    color+=vec3f(.36,.54,.52)*max(0.,1.6-length(cell+vec2f(2,2)))*seed*seed;
    return color;
}
@fragment fn fs(v:Point) -> Layer {
    let n=v.object;
    var id=n+16;
    var color=vec3f(0);
    if n<6 { color=lily(v.uv,n); }
    else if n==9 { color=water(v.uv); id=0; }
    else {
        id=array<u32,3>(0x120201,0x340101,0x120101)[n-6];
        color=koi(v.uv,n);
    }
    let bytes=vec3u(id,id>>8,id>>16)&vec3u(255);
    return Layer(vec4f(color,1),vec4f(vec3f(bytes)/255,1));
}
