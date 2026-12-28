// Deliberately point-sampled hard edges. The reference evaluates the
// identical scene at sixteen regular subpixel locations in linear RGB.
@group(0) @binding(0) var<uniform> view:vec4u;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
fn chart(p:vec2f) -> vec3f {
    let n=u32(p.x)/128;
    let slope=array<f32,5>(0.,.125,.375,.625,.875)[n];
    let w=array<f32,4>(1.,2.5,9.,4.)[u32(p.y)/96];
    let t=p.y-slope*(p.x-128*f32(n));
    let stripe=fract(t/24)*24<w;
    if p.y>=288 { return vec3f(select(.50,.54,stripe)); }
    return vec3f(select(.008,.98,stripe));
}
fn distance_to(p:vec2f,a:vec2f,b:vec2f) -> f32 {
    let v=b-a;
    return length(p-a-v*clamp(dot(p-a,v)/dot(v,v),0,1));
}
fn city(p:vec2f) -> vec3f {
    let x=p.x;
    let y=p.y;
    let navy=vec3f(.004,.008,.025);
    let plum=vec3f(.076,.026,.083);
    let ore=vec3f(.64,.079,.044);
    let cream=vec3f(1,.77,.39);
    let disk=vec2f(407,154);
    let d=length(p-disk);
    var color=mix(vec3f(.15,.031,.17),vec3f(1,.36,.126),min(y/235,1.));
    color+=vec3f(.35,.12,.03)*exp(-abs(d-89)*.03);
    if d<89 { color=cream+vec3f(.14,.13,.14)*(1-d/89); }
    let cloud=y+3*sin(x*.016)+sin(x*.038);
    if (cloud>69 && cloud<73 && x<301) || (cloud>113 && cloud<115 && x>358) ||
       (cloud>127 && cloud<131 && x>453) { color=mix(color,vec3f(1,.45,.29),.55); }
    let ridge=202+19*sin(.009*x-1)+7*sin(x*.047)+3*sin(.097*x);
    if y>ridge { color=vec3f(.47,.102,.086); }
    if y>222+14*cos(x*.023)+7*sin(x*.057) { color=vec3f(.255,.059,.083); }
    let block=floor(x/14);
    let skyline=226+24*sin(.009*x)-14*sin(12.7*block)-9*cos(7.1*block);
    if y>skyline {
        color=plum;
        if fract(x/4)<.34 && fract(y/7)<.39 && sin(block*71)>0 { color=ore; }
    }
    if y>266 {
        let wave=sin(y*1.8)+.5*cos(y*4.2)+.25*cos(x*.163+y);
        let shine=abs(x-disk.x+wave*13)<(y-242)*(.49+.22*wave);
        color=mix(vec3f(.22,.044,.095),vec3f(.016,.022,.068),(y-266)/118);
        if shine && wave>-.27 { color=mix(ore,cream,clamp(wave*.54+.29,0.,1.)); }
        if fract(y*.38)<.3 && cos(x*.05+y*.8)>.2 { color*=.48; }
    }
    // Tapered towers, suspended deck and a fan of diagonal stays.
    let deck=232-x*.092;
    let tower=select(491.,166.,x<328);
    let head=select(69.,39.,x<328);
    let foot=232-tower*.092;
    let side=select(1.,-1.,x<tower);
    let u=abs(x-tower);
    if y<deck && y>=head {
        let spacing=16.;
        let slope=(foot-head)/(y-head+.001);
        let reach=u*slope;
        let anchor=clamp(round(reach/spacing),1.,10.)*spacing;
        let gap=abs(u-anchor*(y-head)/(foot-head));
        if gap<.82 { color=navy; }
        if gap<.35 && side>0 { color=plum; }
    }
    if y>=head-9 && y<288 && u<5+.032*(y-head) {
        color=select(navy,ore,x<tower-2);
    }
    if y>=277 && y<294 && u<22 { color=navy; }
    if y>=head-12 && y<head-8 && u<2 { color=cream; }
    if abs(y-deck)<5.1 || abs(y-deck+11)<.72 ||
       (y<deck && y>deck-11 && fract(x/7)<.16) { color=navy; }
    if abs(y-deck-5)<1 { color=ore; }
    if abs(y-deck+4)<.84 && fract(x/11)<.22 { color=cream; }
    for(var i=0;i<3;i++) {
        let t=f32(i);
        let v=p-vec2f(272+t*23,48+8*sin(t*2.4));
        if distance_to(v,vec2f(-8,-3),vec2f(0,1))<.84 ||
           distance_to(v,vec2f(0,1),vec2f(7,-4))<.84 { color=navy; }
    }
    if y>308+.2*x+7*sin(.049*x) || y>337+.27*(640-x)+6*cos(.061*x) { color=navy; }
    return color;
}
@fragment fn fs(@builtin(position) pos:vec4f) -> @location(0) vec4f {
    let count=clamp(view.y,1u,4u);
    var sum=vec3f(0);
    for(var j=0u;j<count;j++) {
        for(var i=0u;i<count;i++) {
            let p=floor(pos.xy)+(vec2f(f32(i),f32(j))+.5)/f32(count);
            if view.x==1 { sum+=chart(p); } else { sum+=city(p); }
        }
    }
    return vec4f(sum/f32(count*count),1);
}
