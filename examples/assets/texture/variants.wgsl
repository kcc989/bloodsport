@group(0) @binding(0) var tex:texture_2d<f32>;
@group(0) @binding(1) var tap:sampler;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
  return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
@fragment fn fs(@builtin(position) p:vec4f) -> @location(0) vec4f {
  let uv=array<vec2f,5>(vec2f(0),vec2f(1),vec2f(.5),vec2f(.125,.375),vec2f(.75,.25));
  return textureSampleLevel(tex,tap,uv[u32(p.x)],0);
}
