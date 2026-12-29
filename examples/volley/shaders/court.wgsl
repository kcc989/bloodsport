// The court, the ball and the paddles. One triangle fills the picture, and each pixel follows its ray.
// The output is linear light. The bloom stages of the SDK make the glow and the final colors.
struct Rows { r:array<vec4f,20> }
@group(0) @binding(0) var<uniform> u:Rows;

const NEAR=vec3f(0.10,0.75,1.35);
const FAR=vec3f(1.55,0.42,0.13);

@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}

// How much of a pixel a line covers. `foot` is the size of the pixel on the surface.
fn stroke(d:f32,width:f32,foot:f32) -> f32 {
    let f=max(foot,1e-4);
    return clamp((width-abs(d))/f+.5,0.,1.)*min(1.,2.*width/f);
}
fn grid(v:f32,step:f32,width:f32,foot:f32) -> f32 {
    let line=stroke((fract(v/step+.5)-.5)*step,width,foot);
    // Lines that are too close to see one by one become an even tone.
    return mix(line,2.*width/step,smoothstep(.25,.6,foot/step));
}
fn box2(p:vec2f,half:vec2f,round:f32) -> f32 {
    let q=abs(p)-half+round;
    return length(max(q,vec2f(0)))+min(max(q.x,q.y),0.)-round;
}
fn turn_back(q:vec4f,v:vec3f) -> vec3f {
    let t=2.*cross(-q.xyz,v);
    return v+q.w*t+cross(-q.xyz,t);
}
fn ball_light() -> vec3f { return mix(vec3f(3.0,2.6,1.8),vec3f(4.6,.95,.28),u.r[9].x); }

// A digit from seven bars. p is from -1 to 1 in y and -.6 to .6 in x.
fn bar(p:vec2f,a:vec2f,b:vec2f) -> f32 {
    let d=b-a;
    return length(p-a-d*clamp(dot(p-a,d)/dot(d,d),0.,1.));
}
fn digit(p:vec2f,n:u32) -> f32 {
    let masks=array<u32,10>(63u,6u,91u,79u,102u,109u,125u,7u,127u,111u);
    let m=masks[min(n,9u)];
    let x=.46; let y=.86;
    var d=9.;
    if ((m&1u)!=0u) { d=min(d,bar(p,vec2f(-x,y),vec2f(x,y))); }
    if ((m&2u)!=0u) { d=min(d,bar(p,vec2f(x,y),vec2f(x,0))); }
    if ((m&4u)!=0u) { d=min(d,bar(p,vec2f(x,0),vec2f(x,-y))); }
    if ((m&8u)!=0u) { d=min(d,bar(p,vec2f(-x,-y),vec2f(x,-y))); }
    if ((m&16u)!=0u) { d=min(d,bar(p,vec2f(-x,-y),vec2f(-x,0))); }
    if ((m&32u)!=0u) { d=min(d,bar(p,vec2f(-x,0),vec2f(-x,y))); }
    if ((m&64u)!=0u) { d=min(d,bar(p,vec2f(-x,0),vec2f(x,0))); }
    return d;
}

// Light and cover of a paddle on a ray. xyz is light and w is how much it hides.
fn paddle(o:vec3f,dir:vec3f,k:u32,foot:f32) -> vec4f {
    let place=u.r[4u+2u*k];
    let half=u.r[5u+2u*k].xy;
    let t=(place.z-o.z)/dir.z;
    if (t<=0.) { return vec4f(0); }
    let p=o.xy+dir.xy*t-place.xy;
    let f=max(foot*t,1e-4);
    let d=box2(p,half,.13);
    let inside=clamp(.5-d/f,0.,1.);
    let edge=stroke(d+.025,.025,f);
    let cross_=max(stroke(p.x,.008,f)*step(abs(p.y),.16),stroke(p.y,.008,f)*step(abs(p.x),.16));
    let tone=select(FAR,NEAR,k==0u);
    let flash=place.w*place.w;
    let light=tone*(edge*(1.5+3.*flash)+inside*(.05+.5*flash)+cross_*.5*inside);
    return vec4f(light,inside*.22);
}

fn wall(p:vec3f,n:vec3f,dir:vec3f,t:f32,foot:f32) -> vec3f {
    let size=u.r[8];
    let ball=u.r[2].xyz;
    let side=abs(n.x)>.5;
    let across=select(p.x/size.x,p.y/size.y,side);
    let slant=max(abs(dot(dir,n)),1e-3);
    let fz=foot*t/slant;
    let fa=foot*t;
    let tint=mix(FAR,NEAR,smoothstep(-size.z,size.z,p.z));
    let calm=mix(tint,vec3f(.16,.2,.5),.62);
    var c=vec3f(.0015,.0025,.008)+calm*.005;
    let beyond=smoothstep(size.z,size.z+2.6,abs(p.z));
    var lines=grid(p.z,2.,.008,fz)*.26;
    let cells=select(4.,3.,side);
    lines=max(lines,grid(across,1./cells,.008/select(size.x,size.y,side),fa/select(size.x,size.y,side))*.26);
    c+=calm*lines;
    // The middle and the two ends.
    c+=vec3f(.5,.55,.8)*stroke(p.z,.03,fz)*.7;
    c+=NEAR*stroke(p.z-size.z,.045,fz)*1.1+FAR*stroke(p.z+size.z,.045,fz)*1.1;
    // The ring shows how deep the ball is.
    let hot=ball_light();
    let live=select(0.,1.,u.r[7].w<1.5);
    c+=hot*stroke(p.z-ball.z,.025,fz)*.4*live;
    // The ball lights the walls.
    let to=ball-p;
    let d2=dot(to,to);
    c+=hot*max(0.,-dot(to,-n))*.035/(d2*sqrt(d2)+.02);
    for (var i=0u;i<4u;i++) {
        let hit=u.r[10u+i];
        let d=distance(p,hit.xyz);
        c+=hot*exp(-pow((d-hit.w*5.)*7.,2.))*exp(-hit.w*5.)*.4;
    }
    // A soft mirror of the ball.
    let r=reflect(dir,n);
    let along=max(0.,dot(to,r));
    let miss=length(to-r*along);
    let shine=.004+.4*pow(1.-slant,4.);
    c+=hot*exp(-miss*miss*16.)*shine*.45;
    return c*mix(1.,.12,beyond);
}

fn end_wall(p:vec2f,t:f32,foot:f32) -> vec3f {
    let f=foot*t;
    let cheer=u.r[1].w;
    let phase=u.r[7].w;
    let beat=.5+.5*sin(u.r[1].z*7.);
    var c=vec3f(.001,.002,.006);
    let mine=digit((p-vec2f(-1.15,.25))/.95,u32(u.r[5].z));
    let its=digit((p-vec2f(1.15,.25))/.95,u32(u.r[5].w));
    var a=.42+1.6*max(0.,cheer)*beat;
    var b=.42+1.6*max(0.,-cheer)*beat;
    if (phase==3.) { a=.7+1.3*beat; b=.12; }
    if (phase==4.) { b=.7+1.3*beat; a=.12; }
    c+=NEAR*(stroke(mine*.95,.075,f)+.25*exp(-mine*7.))*a;
    c+=FAR*(stroke(its*.95,.075,f)+.25*exp(-its*7.))*b;
    // One mark for each rival. The marks up to this rival are bright.
    for (var i=0u;i<5u;i++) {
        let d=length(p-vec2f((f32(i)-2.)*.34,-1.35))-.06;
        c+=FAR*clamp(.5-d/f,0.,1.)*select(.12,.95,f32(i)<=u.r[7].z);
    }
    return c;
}

fn over(under:vec3f,top:vec4f) -> vec3f { return under*(1.-top.w)+top.rgb; }

@fragment fn fs(@builtin(position) pixel:vec4f) -> @location(0) vec4f {
    let size=u.r[8];
    let foot=1./u.r[0].w;
    let eye=u.r[0].xyz;
    let flat_=vec3f((pixel.x-.5*u.r[1].x)*foot,(.5*u.r[1].y-pixel.y)*foot,-1.);
    let ball=u.r[2];
    // Depth along -z of the first wall. Each depth is also the distance on this ray.
    // A ray straight ahead must still go toward the wall that it gets.
    let toward=select(flat_.xy,vec2f(1e-6),abs(flat_.xy)<vec2f(1e-6));
    let bound=select(-size.xy,size.xy,toward>vec2f(0));
    let tx=(bound.x-eye.x)/toward.x;
    let ty=(bound.y-eye.y)/toward.y;
    let tz=eye.z+size.z+3.4;
    let t=min(tz,min(tx,ty));
    let p=eye+flat_*t;
    let dir=normalize(flat_);
    var c:vec3f;
    if (t==tz) { c=end_wall(p.xy,t,foot); }
    else {
        var n=vec3f(-sign(toward.x),0,0);
        if (ty<tx) { n=vec3f(0,-sign(toward.y),0); }
        c=wall(p,n,dir,t,foot);
    }
    // Outside of the opening of the court there is only a dark frame.
    let open=eye.xy+flat_.xy*(eye.z-size.z);
    let frame=box2(open,size.xy,.02);
    if (frame>0.) {
        c=c*exp(-frame*2.4)*.35+NEAR*exp(-frame*9.)*.10;
    }

    if (ball.z<=u.r[6].z) { c=draw_ball(c,eye,dir,foot,ball); }
    c=over(c,paddle(eye,flat_,1u,foot));
    if (ball.z>u.r[6].z) { c=draw_ball(c,eye,dir,foot,ball); }
    c=over(c,paddle(eye,flat_,0u,foot));
    return vec4f(max(c,vec3f(0)),1);
}

fn draw_ball(under:vec3f,eye:vec3f,dir:vec3f,foot:f32,ball:vec4f) -> vec3f {
    let to=ball.xyz-eye;
    let along=dot(to,dir);
    if (along<.3 || u.r[7].w>2.5) { return under; }
    let miss=length(to-dir*along);
    let cover=clamp((ball.w-miss)/(foot*along)+.5,0.,1.);
    let hot=ball_light();
    var c=under+hot*exp(-max(0.,miss-ball.w)*7.)*.05;
    if (cover>0.) {
        let deep=sqrt(max(0.,ball.w*ball.w-miss*miss));
        let n=normalize(dir*(along-deep)-to);
        // The stripes make the spin visible.
        let q=turn_back(u.r[3],n);
        let stripe=min(min(abs(q.x),abs(q.y)),abs(q.z));
        let dark=smoothstep(.10,.16,stripe);
        let rim=pow(1.-max(0.,-dot(n,dir)),2.);
        let wait=select(1.,.75+.35*sin(u.r[1].z*5.),u.r[7].w==0.);
        c=mix(c,hot*(mix(.22,1.,dark)*(.75+.35*n.y)+rim*.6)*wait,cover);
    }
    return c;
}
