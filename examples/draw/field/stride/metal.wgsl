struct View {
    current:mat4x4f, previous:mat4x4f,
    depth:vec4f, previous_depth:vec4f,
    frame:vec4f, trust:vec4f,
}
@group(0) @binding(0) var<uniform> view:View;
struct Metal {
    @builtin(position) position:vec4f,
    @location(0) point:vec3f,
}
@vertex fn vs(@location(0) point:vec3f) -> Metal {
    return Metal(view.current*vec4f(point,1),point);
}
@fragment fn fs(s:Metal) -> @location(0) vec4f {
    let n=normalize(cross(dpdy(s.point),dpdx(s.point)));
    let light=dot(n,normalize(vec3f(-.12,.8,.95)));
    let rim=1.-abs(dot(n,vec3f(-.8,0,.6)));
    var c=mix(vec3f(.006,.025,.09),vec3f(.4,.84,.97),smoothstep(-.1,.85,light));
    c+=vec3f(.95,.58,.25)*smoothstep(.55,.88,rim);
    return vec4f(c,dot(view.depth,vec4f(s.point,1)));
}
