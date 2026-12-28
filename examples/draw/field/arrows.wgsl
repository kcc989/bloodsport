@group(0) @binding(0) var vectors:texture_2d<f32>;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
@fragment fn fs(@builtin(position) p:vec4f) -> @location(0) vec4f {
    let v=textureLoad(vectors,vec2i(p.xy),0);
    if v.w<=0 { return vec4f(0,0,0,1); }
    return vec4f((v.xy*vec2f(2,1)+128)/255,v.z*96/255,1);
}
