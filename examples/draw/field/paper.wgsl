struct View {
    current:mat4x4f, previous:mat4x4f,
    depth:vec4f, previous_depth:vec4f,
    frame:vec4f, trust:vec4f,
}
@group(0) @binding(0) var<uniform> view:View;
struct Paper {
    @builtin(position) position:vec4f,
    @location(0) color:vec4f,
}
@vertex fn vs(@location(0) point:vec3f,@builtin(vertex_index) index:u32) -> Paper {
    let colors=array<vec3f,12>(
        vec3f(.02,.29,.5),vec3f(.02,.85,.82),vec3f(.025,.32,.65),vec3f(.002,.033,.14),
        vec3f(.92,1,.7),vec3f(.91,.53,.16),vec3f(.98,.2,.05),vec3f(.63,1,.89),
        vec3f(.01,.35,.59),vec3f(.003,.09,.28),vec3f(.04,.7,.76),vec3f(.005,.05,.27));
    let p=vec4f(point,1);
    return Paper(view.current*p,vec4f(colors[index],dot(view.depth,p)));
}
@fragment fn fs(p:Paper) -> @location(0) vec4f {
    return p.color;
}
